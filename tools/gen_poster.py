#!/usr/bin/env python3
"""Pôster da piloto para o telão do pórtico (1024x512).

Antes: godot --path . --script res://tools/render_poster.gd  (gera build/poster_pilot.png)
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
FONT = ROOT / "assets" / "fonts" / "Montserrat-Italic.ttf"
W, H = 1024, 512
NAVY, CREAM, CORAL, TEAL = (17, 22, 44), (244, 232, 205), (240, 96, 76), (28, 128, 140)


def font(size, weight):
    f = ImageFont.truetype(str(FONT), size)
    f.set_variation_by_axes([weight])
    return f


def background():
    stops = [(0.0, NAVY), (0.55, (58, 38, 78)), (0.80, (170, 74, 92)), (1.0, (244, 146, 88))]
    column = Image.new("RGB", (1, H))
    for y in range(H):
        t = y / (H - 1)
        for (a, ca), (b, cb) in zip(stops, stops[1:]):
            if a <= t <= b:
                k = (t - a) / (b - a)
                column.putpixel((0, y), tuple(round(ca[i] + (cb[i] - ca[i]) * k) for i in range(3)))
    img = column.resize((W, H))
    d = ImageDraw.Draw(img)
    d.ellipse((250, 330, 530, 610), fill=(255, 190, 116))  # sol atrás da piloto
    d.rectangle((0, 452, W, H), fill=(24, 34, 62))
    for i, y in enumerate(range(462, H, 13)):  # ondas
        points = [(x, y + (6 if ((x // 26) + i) % 2 else 0)) for x in range(-26, W + 27, 26)]
        d.line(points, fill=TEAL if i % 2 == 0 else (60, 74, 110), width=4, joint="curve")
    return img


def main():
    img = background()
    portrait = Image.open(ROOT / "build" / "poster_pilot.png").convert("RGBA")
    portrait = portrait.crop(portrait.getbbox())
    scale = 500 / portrait.height
    portrait = portrait.resize((round(portrait.width * scale), 500), Image.LANCZOS)
    img.paste(portrait, (245 - portrait.width // 2, H - portrait.height), portrait)

    d = ImageDraw.Draw(img)
    x = 492
    d.text((x, 72), "MARÉ ALTA", font=font(78, 900), fill=CREAM)
    d.text((x + 3, 170), "FESTIVAL", font=font(62, 800), fill=CORAL)
    d.text((x + 3, 254), "CIRCUITO DA COSTA · 2,5 KM", font=font(27, 700), fill=CREAM)
    d.polygon([(x + 16, 322), (x + 292, 322), (x + 272, 384), (x - 4, 384)], fill=CORAL)
    d.text((x + 34, 334), "NARA  #07", font=font(36, 850), fill=NAVY)
    out = ROOT / "assets" / "textures" / "screen_poster.png"
    img.save(out, optimize=True)
    print(out.relative_to(ROOT), f"{out.stat().st_size / 1024:.0f} kB")


if __name__ == "__main__":
    main()
