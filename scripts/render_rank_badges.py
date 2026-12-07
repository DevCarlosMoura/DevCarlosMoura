"""Render transparent, looping WebP badges for all eight ranks. Requires numpy and Pillow."""

import argparse
from math import cos, pi, sin, tau
from pathlib import Path
from random import Random

import numpy as np
from PIL import Image, ImageDraw, ImageFont


SIZE = 320
FRAMES = 60
FRAME_DURATION = 50
PALETTES = {
    "F": ("#3d546e", "#91adca", "#e1edff"),
    "E": ("#166c43", "#40e994", "#e1ffd1"),
    "D": ("#116181", "#35d8ff", "#d8fdff"),
    "C": ("#233794", "#5487ff", "#e2edff"),
    "B": ("#55278e", "#aa6cff", "#f6e3ff"),
    "A": ("#9b244d", "#ff567e", "#ffe5e2"),
    "S": ("#b8490d", "#ff9c32", "#fff3c3"),
    "SS": ("#a56b19", "#ffcf65", "#fffbea"),
}

Y, X = (np.indices((SIZE, SIZE), dtype=np.float32) - (SIZE - 1) / 2) / (SIZE / 2)
RADIUS = np.hypot(X, Y)
ANGLE = np.arctan2(Y, X)


def rgb(hex_color):
    return np.array(tuple(int(hex_color[i:i + 2], 16) for i in (1, 3, 5)))


def gaussian(value, width):
    return np.exp(-np.square(value / width))


def paint(pixels, color, opacity):
    opacity = np.clip(opacity, 0, 1)[..., None]
    pixels[:, :, :3] = pixels[:, :, :3] * (1 - opacity) + color * opacity
    pixels[:, :, 3:] = pixels[:, :, 3:] * (1 - opacity) + opacity


def title_layer(rank, color, font_path):
    image = Image.new("RGBA", (SIZE, SIZE))
    draw = ImageDraw.Draw(image)
    letter_font = ImageFont.truetype(str(font_path), 146)
    left, top, right, bottom = letter_font.getbbox(rank)
    fit = min(132 / (right - left), 81 / (bottom - top))
    letter_font = letter_font.font_variant(size=round(146 * fit))
    left, top, right, bottom = letter_font.getbbox(rank)
    label_font = ImageFont.load_default(size=13)
    center = SIZE / 2
    title_position = (center - (left + right) / 2, center - (top + bottom) / 2 - 2)
    outline = tuple(int(channel * 0.21) for channel in color) + (232,)
    draw.text(title_position, rank, font=letter_font, fill=(246, 252, 255, 255),
              stroke_width=2, stroke_fill=outline)
    label = "D E V   R A N K"
    draw.text((center, center + 57), label, font=label_font, anchor="mm",
              fill=tuple(color) + (255,), stroke_width=1, stroke_fill=outline)
    return image


def sparks():
    random = Random(139)
    return [(random.uniform(-pi, 0), random.random(), random.uniform(0.16, 0.34),
             random.uniform(0.7, 1.5), random.uniform(-0.14, 0.14)) for _ in range(26)]


def draw_sparks(pixels, phase, light, particles):
    draw = ImageDraw.Draw(pixels)
    for angle, offset, lift, width, drift in particles:
        age = (phase / tau + offset) % 1
        x = (1 + 0.59 * cos(angle) + drift * age) * SIZE / 2
        y = (1 + 0.59 * sin(angle) - lift * age) * SIZE / 2
        strength = sin(pi * age) ** 2
        tint = tuple(light) + (int(200 * strength),)
        size = width * strength
        draw.ellipse((x - size, y - size, x + size, y + size), fill=tint)


def frame_at(phase, palette, title, particles):
    shade, flame, light = palette
    rim = (0.56 + 0.023 * np.sin(3 * ANGLE + 0.5) + 0.017 * np.sin(9 * ANGLE - 0.2)
           + 0.015 * np.cos(16 * ANGLE + 1.7) * np.sin(phase + 4 * ANGLE))
    height = RADIUS - rim
    # Sample closer to the base as the current rises, bending the plumes upward.
    lift = np.maximum(height, 0)
    angle = np.arctan2(Y + 1.1 * lift, X)
    angle += 0.083 * np.sin(5 * angle + 15 * height - phase)
    tongues = np.clip(0.43 + 0.24 * np.sin(12 * angle + 2.3)
                      + 0.21 * np.cos(7 * angle - 1.5) + 0.22 * np.sin(19 * angle + 0.4), 0, 1)
    billow = (0.54 + 0.28 * np.sin(5 * angle - 19 * height + 2 * phase)
              + 0.18 * np.sin(9 * angle - 28 * height + 3 * phase + 1.7))
    upward = 0.5 - 0.5 * np.sin(ANGLE)
    crest = 0.032 + tongues ** 1.75 * (0.13 + 0.17 * upward) * (0.52 + 0.72 * billow)
    edge = crest - height
    body = np.clip(edge / 0.07, 0, 1) * np.clip((height + 0.070) / 0.074, 0, 1)
    curls = (0.56 + 0.25 * np.sin(22 * angle + 31 * height - 3 * phase)
             + 0.19 * np.cos(15 * angle - 41 * height + 2 * phase))
    patches = 0.55 + 0.45 * np.sin(7 * angle - 13 * height + 1.2) ** 2
    core = gaussian(height + 0.010 * np.sin(18 * angle + 2 * phase), 0.026)
    inner_fade = np.clip((RADIUS - 0.40) / 0.10, 0, 1)

    pixels = np.zeros((SIZE, SIZE, 4), dtype=np.float32)
    paint(pixels, shade, 0.38 * gaussian(height, 0.142) * patches * inner_fade)
    paint(pixels, shade, 0.7 * body * (0.45 + 0.55 * billow))
    paint(pixels, flame, 0.94 * body * (0.33 + 0.67 * curls) * patches)
    paint(pixels, light, 0.76 * core * patches * (0.24 + 0.76 * curls))
    paint(pixels, light, 0.61 * body * tongues * billow * gaussian(height - 0.059, 0.079))
    paint(pixels, flame, 0.26 * tongues * curls * gaussian(edge + 0.015, 0.029))

    # Convert the premultiplied working pixels to straight RGBA for WebP.
    alpha = pixels[:, :, 3:]
    np.divide(pixels[:, :, :3], np.maximum(alpha, 1 / 255), out=pixels[:, :, :3])
    alpha *= 255
    image = Image.fromarray(np.clip(pixels, 0, 255).astype(np.uint8))
    draw_sparks(image, phase, light, particles)
    image.alpha_composite(title)
    return image


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, epilog="Font: https://fonts.google.com/specimen/East+Sea+Dokdo"
    )
    parser.add_argument("--font", required=True, type=Path, help="Path to East Sea Dokdo (TrueType)")
    args = parser.parse_args()
    output = Path(__file__).resolve().parents[1] / "assets/dev-rank"
    output.mkdir(parents=True, exist_ok=True)
    particles = sparks()
    for rank, colors in PALETTES.items():
        palette = tuple(map(rgb, colors))
        title = title_layer(rank, palette[2], args.font)
        frames = [frame_at(tau * index / FRAMES, palette, title, particles) for index in range(FRAMES)]
        frames[0].save(output / f"{rank.lower()}-flame.webp", save_all=True, append_images=frames[1:],
                       duration=FRAME_DURATION, loop=0, quality=81, alpha_quality=81, method=3)


if __name__ == "__main__":
    main()
