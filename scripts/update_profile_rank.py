"""Refresh the GitHub profile from its public activity calendar and repositories."""

from collections import Counter
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
from typing import NamedTuple
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


START = "<!-- profile-activity:start -->"
END = "<!-- profile-activity:end -->"
MONTHS = (
    "Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho",
    "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro",
)
RANKS = ((160, "SS"), (120, "S"), (90, "A"), (60, "B"),
         (40, "C"), (20, "D"), (8, "E"), (0, "F"))
CONTRIBUTIONS_PER_DAY = 10
POINTS_PER_ACTIVE_DAY = 3


class PublicCalendar(HTMLParser):
    def __init__(self):
        super().__init__()
        self.dates = {}
        self.labels = {}
        self.tooltip = None

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        if tag == "td" and attrs.get("id") and attrs.get("data-date"):
            self.dates[attrs["id"]] = date.fromisoformat(attrs["data-date"])
        elif tag == "tool-tip" and attrs.get("for"):
            self.tooltip = attrs["for"]
            self.labels[self.tooltip] = []

    def handle_endtag(self, tag):
        if tag == "tool-tip":
            self.tooltip = None

    def handle_data(self, data):
        if self.tooltip:
            self.labels[self.tooltip].append(data)

    def activities(self):
        result = {}
        for cell, day in self.dates.items():
            label = " ".join("".join(self.labels.get(cell, [])).split())
            match = re.match(r"(No|[\d,]+) contributions?\b", label)
            if match:
                count = match[1]
                result[day] = 0 if count == "No" else int(count.replace(",", ""))
        return result


def request(url, *, token=None):
    headers = {"User-Agent": "Profile-Activity-README", "Accept-Language": "en-US"}
    if token:
        headers.update({"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"})
    with urlopen(Request(url, headers=headers), timeout=20) as response:
        return response.read().decode("utf-8")


def today_in_sao_paulo():
    try:
        local = ZoneInfo("America/Sao_Paulo")
    except ZoneInfoNotFoundError:
        local = timezone(timedelta(hours=-3))
    return datetime.now(local).date()


def public_activities(login, start, end):
    calendar = {}
    for year in range(start.year, end.year + 1):
        first = max(start, date(year, 1, 1))
        last = min(end, date(year, 12, 31))
        args = urlencode({"from": first.isoformat(), "to": last.isoformat()})
        parser = PublicCalendar()
        parser.feed(request(f"https://github.com/users/{login}/contributions?{args}"))
        parser.close()
        calendar.update(parser.activities())

    required = {start + timedelta(days=i) for i in range((end - start).days + 1)}
    if not required.issubset(calendar):
        raise RuntimeError("O calendário público não retornou todos os dias do período.")
    return {day: calendar[day] for day in required}


def main_languages(login, token):
    counts = Counter()
    page = 1
    while True:
        args = urlencode({"type": "owner", "per_page": 100, "page": page})
        repos = json.loads(request(f"https://api.github.com/users/{login}/repos?{args}", token=token))
        counts.update(repo["language"] for repo in repos
                      if repo["language"] and not repo["fork"] and not repo["archived"]
                      and not repo["private"])
        if len(repos) < 100:
            break
        page += 1
    return sorted(counts.items(), key=lambda item: (-item[1], item[0].casefold()))[:5]


class MonthActivity(NamedTuple):
    name: str
    contributions: int
    active_days: int
    points: int
    rank: str

    def table_row(self, *, ongoing=False):
        name = self.name + " *(em andamento)*" if ongoing else self.name
        return (f"| {name} | {self.contributions} | {self.active_days} | "
                f"{self.points} | **{self.rank}** |")


def summarize_month(month, counts):
    active_days = sum(count > 0 for count in counts)
    points = POINTS_PER_ACTIVE_DAY * active_days + sum(min(count, CONTRIBUTIONS_PER_DAY) for count in counts)
    rank = next(rank for minimum, rank in RANKS if points >= minimum)
    name = f"{MONTHS[month.month - 1]} de {month.year}"
    return MonthActivity(name, sum(counts), active_days, points, rank)


def render(login, current, previous, calendar, languages):
    this_month = summarize_month(current, [count for day, count in calendar.items() if day >= current])
    last_month = summarize_month(previous, [count for day, count in calendar.items() if day < current])
    ranges = " · ".join(f"{rank} a partir de {minimum}" for minimum, rank in reversed(RANKS))
    language_rows = ["| Linguagem principal | Repositórios públicos |", "| --- | ---: |"]
    language_rows.extend(f"| {language} | {total} |" for language, total in languages)
    language_table = "\n".join(language_rows) if languages else "Sem linguagens detectadas nestes repositórios."

    return f"""<p align="center">
  <img src="./assets/dev-rank/{this_month.rank.lower()}-flame.webp" width="280" height="280" alt="Dev Rank {this_month.rank} em {this_month.name}">
  <br>
  <strong>{this_month.name} · {this_month.points} pontos</strong>
  <br>
  {this_month.contributions} contribuições · {this_month.active_days} dias ativos
</p>

<details>
<summary>Ver estatísticas e regras do rank</summary>

| Período | Contribuições | Dias ativos | Pontos | Rank |
| --- | ---: | ---: | ---: | :---: |
{this_month.table_row(ongoing=True)}
{last_month.table_row()}

O rank acompanha o volume e a frequência das contribuições visíveis no [calendário público](https://github.com/{login}?tab=overview). A atualização é diária pelo GitHub Actions.

Cada contribuição vale 1 ponto, com até {CONTRIBUTIONS_PER_DAY} pontos de contribuição por dia. Cada dia com atividade vale mais {POINTS_PER_ACTIVE_DAY} pontos.

{ranges}.

**Linguagens principais** nos repositórios públicos próprios e ativos.

{language_table}

</details>"""


def update_readme(path, dashboard):
    original = path.read_text(encoding="utf-8")
    if original.count(START) != 1 or original.count(END) != 1 or original.index(START) > original.index(END):
        raise RuntimeError("A seção de atividade do README precisa dos dois marcadores.")
    before, rest = original.split(START)
    _, after = rest.split(END)
    updated = f"{before}{START}\n{dashboard}\n{END}{after}"
    if updated != original:
        path.write_text(updated, encoding="utf-8")


def main():
    login = os.environ.get("GITHUB_REPOSITORY_OWNER", "DevCarlosMoura")
    if not re.fullmatch(r"[A-Za-z\d-]{1,39}", login):
        raise ValueError("Nome de usuário do GitHub inválido.")
    login = quote(login, safe="")
    end = today_in_sao_paulo()
    current = end.replace(day=1)
    previous = (current - timedelta(days=1)).replace(day=1)
    calendar = public_activities(login, previous, end)
    languages = main_languages(login, os.environ.get("GITHUB_TOKEN"))
    root = Path(__file__).resolve().parents[1]
    update_readme(root / "README.md", render(login, current, previous, calendar, languages))


if __name__ == "__main__":
    main()
