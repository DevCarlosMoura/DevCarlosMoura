"""Render transparent, looping WebP badges for all eight ranks. Requires numpy and Pillow."""

import argparse
from math import cos, pi, sin, tau
from pathlib import Path
from random import Random

import numpy as np
from PIL import Image, ImageDraw, ImageFont


SIZE = 320
FRAMES = 40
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
    badge = (center - 32, center - 63, center + 32, center - 57)
    draw.line((badge[0], center - 60, center - 12, center - 60), fill=tuple(color) + (110,))
    draw.line((center + 12, center - 60, badge[2], center - 60), fill=tuple(color) + (110,))
    draw.polygon(((center, badge[1]), (center + 4, center - 60), (center, badge[3]),
                  (center - 4, center - 60)), fill=tuple(color) + (210,))
    return image


def sparks():
    random = Random(139)
    return [(random.uniform(-pi, pi), random.random(), random.uniform(0.22, 0.40),
             random.uniform(0.7, 2.1), random.uniform(-0.20, 0.20)) for _ in range(42)]


def draw_sparks(pixels, phase, light, particles):
    draw = ImageDraw.Draw(pixels)
    for angle, offset, length, width, drift in particles:
        age = (phase / tau + offset) % 1
        if not 0.04 < age < 0.90:
            continue
        radius = 0.58 + length * age
        direction = angle + drift * age
        x = (1 + cos(direction) * radius) * SIZE / 2
        y = (1 + sin(direction) * radius) * SIZE / 2
        strength = sin(pi * age) ** 1.4
        tint = tuple(int(value * (0.55 + 0.45 * strength)) for value in light) + (255,)
        size = width * strength
        draw.ellipse((x - size, y - size, x + size, y + size), fill=tint)


def frame_at(phase, palette, title, particles):
    shade, flame, light = palette
    swirl = ANGLE + 2.8 * (RADIUS - 0.56)
    rim = 0.585 + 0.012 * np.sin(11 * swirl - 2 * phase) + 0.008 * np.cos(23 * swirl + phase)
    tongues = np.power(0.5 + 0.5 * np.sin(13 * swirl - 2 * phase + np.sin(5 * ANGLE + phase)), 2)
    flicker = 0.5 + 0.5 * np.sin(27 * swirl + 3 * phase + 1.3 * np.cos(7 * swirl - phase))
    crest = rim + 0.04 + tongues * (0.13 + 0.08 * flicker)
    heat = np.clip((crest - RADIUS) / 0.095, 0, 1)
    texture = 0.43 + 0.35 * np.sin(9 * swirl - 2 * phase) ** 2 + 0.22 * flicker

    pixels = np.zeros((SIZE, SIZE, 4), dtype=np.float32)
    paint(pixels, shade, 0.55 * gaussian(RADIUS - rim, 0.14) * texture)
    paint(pixels, shade, heat * texture * np.clip((RADIUS - 0.51) / 0.13, 0, 1))
    paint(pixels, flame, heat * texture * np.clip((RADIUS - 0.54) / 0.045, 0, 1))
    paint(pixels, light, 0.9 * gaussian(RADIUS - rim, 0.026) * texture)
    paint(pixels, light, 0.48 * heat * tongues * flicker * gaussian(RADIUS - (rim + 0.069), 0.084))
    paint(pixels, flame, 0.32 * flicker * gaussian(RADIUS - crest - 0.025, 0.014))

    disk = np.clip((0.557 - RADIUS) * 170, 0, 1)
    paint(pixels, np.array((7, 12, 22)), disk * 0.075)
    paint(pixels, shade, disk * 0.23 * gaussian(RADIUS - 0.49, 0.12))
    paint(pixels, flame, 0.47 * gaussian(RADIUS - 0.551, 0.008))
    inner_ticks = np.clip((np.cos(72 * ANGLE) - 0.68) * 3, 0, 1)
    paint(pixels, light, 0.44 * inner_ticks * gaussian(RADIUS - 0.512, 0.013))
    reflection = np.power(0.5 + 0.5 * np.cos(ANGLE + 2.25 + phase), 6)
    paint(pixels, light, 0.56 * reflection * gaussian(RADIUS - 0.552, 0.009))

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
        frames[0].save(output / f"{rank.lower()}.webp", save_all=True, append_images=frames[1:],
                       duration=80, loop=0, quality=83, method=4)


if __name__ == "__main__":
    main()
