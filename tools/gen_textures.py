"""Texturas PBR procedurais e originais do cenário (albedo, normal, rugosidade).

    python3 tools/gen_textures.py
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from scipy.ndimage import gaussian_filter

import noise as nz

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets" / "textures"
FONT = ROOT / "assets" / "fonts" / "Montserrat-Italic.ttf"


def save(name: str, arr: np.ndarray) -> None:
    arr = np.clip(arr, 0, 255).astype(np.uint8)
    Image.fromarray(arr).save(OUT / name, optimize=True)
    print("  ", name, arr.shape)


def normal_map(height: np.ndarray, strength: float) -> np.ndarray:
    """Mapa normal (convenção OpenGL, +Y para cima) a partir de altura repetível."""
    du = (np.roll(height, -1, 1) - np.roll(height, 1, 1)) * 0.5
    dv = (np.roll(height, -1, 0) - np.roll(height, 1, 0)) * 0.5
    n = np.dstack([-du * strength, dv * strength, np.ones_like(height)])
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    return (n * 0.5 + 0.5) * 255


def mix(a, b, t):
    t = t[..., None]
    return np.asarray(a, float) * (1 - t) + np.asarray(b, float) * t


def asphalt(size=1024):
    u, v = nz.uv_grid(size)
    f1, _, ident = nz.worley(u, v, 150, seed=1)
    g1, _, ident2 = nz.worley(u, v, 330, seed=2)
    stone = nz.smoothstep(0.62, 0.30, f1) * (ident > 0.35)
    grit = nz.smoothstep(0.6, 0.25, g1)
    patch = nz.fbm(u, v, 4, 5, seed=3)
    fine = nz.fbm(u, v, 128, 3, seed=4)
    base = mix([46, 46, 50], [62, 60, 62], nz.smoothstep(0.35, 0.65, patch))
    base = base + (fine[..., None] - 0.5) * 30
    base = mix(base, np.dstack([70 + ident * 70] * 3) * [1.0, 0.98, 0.95], stone * 0.75)
    base += (grit * (ident2 - 0.5) * 50)[..., None]
    # trincas finas, só em algumas regiões
    c1, c2, _ = nz.worley(u + (nz.fbm(u, v, 9, 4, 7) - .5) * .12, v + (nz.fbm(u, v, 9, 4, 8) - .5) * .12, 5, seed=9)
    crack = nz.smoothstep(0.035, 0.004, c2 - c1) * nz.smoothstep(0.52, 0.66, nz.fbm(u, v, 3, 4, 10))
    base = mix(base, [18, 17, 18], crack)
    height = stone * (0.6 + ident * 0.6) + grit * 0.25 + fine * 0.35 - crack * 1.2
    height = gaussian_filter(height, 0.8, mode="wrap")
    rough = 205 - stone * 40 + (patch - 0.5) * 40 + crack * 30
    save("asphalt_albedo.png", base)
    save("asphalt_normal.png", normal_map(height, 2.6))
    save("asphalt_rough.png", rough)


def dirt(size=1024):
    u, v = nz.uv_grid(size)
    big = nz.fbm(u, v, 5, 6, seed=20)
    fine = nz.fbm(u, v, 96, 4, seed=21)
    p1, _, id1 = nz.worley(u, v, 46, seed=22)
    p2, _, id2 = nz.worley(u, v, 140, seed=23)
    pebble = nz.smoothstep(0.42, 0.18, p1) * (id1 > 0.55)
    small = nz.smoothstep(0.5, 0.2, p2) * (id2 > 0.3)
    base = mix([112, 79, 52], [168, 128, 88], nz.smoothstep(0.3, 0.7, big))
    base += (fine[..., None] - 0.5) * 55
    base = mix(base, mix([92, 82, 72], [196, 176, 150], id1), pebble * 0.85)
    base = mix(base, mix([100, 74, 56], [190, 160, 125], id2), small * 0.6)
    height = pebble * (0.8 + id1) * 2.0 + small * 0.7 + fine * 0.8 + big * 1.5
    height = gaussian_filter(height, 0.7, mode="wrap")
    save("dirt_albedo.png", base)
    save("dirt_normal.png", normal_map(height, 1.8))


def grass(size=512):
    u, v = nz.uv_grid(size)
    big = nz.fbm(u, v, 4, 5, seed=30)
    blades = nz.value(u * 180 + nz.fbm(u, v, 16, 3, 31) * 9, v * 45, 180, seed=32)
    fine = nz.fbm(u, v, 64, 3, seed=33)
    base = mix([52, 70, 30], [128, 118, 52], nz.smoothstep(0.35, 0.68, big))
    base += ((blades - 0.5) * 60 + (fine - 0.5) * 45)[..., None] * [0.9, 1.0, 0.6]
    base = mix(base, [120, 96, 62], nz.smoothstep(0.66, 0.78, nz.fbm(u, v, 7, 4, 34)))
    save("grass_albedo.png", base)


def rock(size=512):
    u, v = nz.uv_grid(size)
    warp = nz.fbm(u, v, 4, 5, seed=40)
    strata = nz.value(u * 3 + warp * 2.0, v * 14 + warp * 5.0, 14, seed=41)
    fine = nz.fbm(u, v, 48, 4, seed=42)
    c1, c2, ident = nz.worley(u + (warp - .5) * .2, v + (fine - .5) * .08, 7, seed=43)
    crack = nz.smoothstep(0.12, 0.0, c2 - c1)
    base = mix([96, 76, 66], [168, 138, 108], nz.smoothstep(0.3, 0.75, strata))
    base += ((fine - 0.5) * 70 + (ident - 0.5) * 24)[..., None]
    base = mix(base, [52, 40, 36], crack * 0.8)
    height = strata * 3 + fine * 2 + (c2 - c1) * 4 - crack * 2
    save("rock_albedo.png", base)
    save("rock_normal.png", normal_map(gaussian_filter(height, 0.8, mode="wrap"), 1.6))


def sand(size=512):
    u, v = nz.uv_grid(size)
    warp = nz.fbm(u, v, 5, 5, seed=50)
    ripple = 0.5 + 0.5 * np.sin((v * 18 + warp * 4) * 2 * np.pi)
    grain = nz.value(u * 256, v * 256, 256, seed=51)
    base = mix([184, 150, 108], [218, 188, 142], warp)
    base += ((grain - 0.5) * 42 + (ripple - 0.5) * 14)[..., None]
    save("sand_albedo.png", base)


def noises(size=512):
    u, v = nz.uv_grid(size)
    r = nz.fbm(u, v, 5, 6, seed=60)
    g = nz.fbm(u, v, 16, 5, seed=61)
    b = nz.fbm(u, v, 64, 3, seed=62)
    f1, _, _ = nz.worley(u, v, 40, seed=63)

    def stretch(a):
        lo, hi = np.percentile(a, 1), np.percentile(a, 99)
        return np.clip((a - lo) / (hi - lo), 0, 1)
    save("noise.png", np.dstack([stretch(r), stretch(g), stretch(b), stretch(f1)]) * 255)


def water(size=512):
    u, v = nz.uv_grid(size)
    h = nz.fbm(u, v, 6, 5, seed=70, gain=0.55) * 6 + nz.fbm(u * 1.0, v, 24, 3, seed=71) * 1.4
    for i, (kx, ky, a) in enumerate([(3, 1, .5), (5, -2, .35), (-2, 7, .2)]):
        h += a * np.sin(2 * np.pi * (kx * u + ky * v) + i * 1.7 + nz.fbm(u, v, 4, 3, 72 + i) * 5)
    save("water_normal.png", normal_map(h, 5.0))


def metal(size=512):
    rng = np.random.default_rng(80)
    u, v = nz.uv_grid(size)
    cloudy = nz.fbm(u, v, 6, 5, seed=81)
    scratch = Image.new("L", (size, size), 0)
    d = ImageDraw.Draw(scratch)
    for _ in range(420):
        x, y = rng.uniform(0, size, 2)
        ang = rng.normal(0.0, 0.18) + (np.pi / 2 if rng.random() < 0.08 else 0)
        length = rng.exponential(30) + 6
        d.line([(x, y), (x + np.cos(ang) * length, y + np.sin(ang) * length)],
               fill=int(rng.uniform(70, 255)), width=1)
    s = np.asarray(scratch.filter(ImageFilter.GaussianBlur(0.4)), float) / 255
    dirtm = nz.smoothstep(0.55, 0.75, nz.fbm(u, v, 4, 5, seed=82))
    base = mix([150, 156, 162], [184, 188, 190], cloudy)
    base = mix(base, [232, 234, 236], s * 0.8)
    base = mix(base, [128, 96, 70], dirtm * 0.45)
    rough = 95 + (cloudy - 0.5) * 80 - s * 45 + dirtm * 100
    orm = np.dstack([np.full_like(rough, 255), rough, 235 - dirtm * 120])
    save("metal_albedo.png", base)
    save("metal_orm.png", orm)


def concrete(size=512):
    u, v = nz.uv_grid(size)
    big = nz.fbm(u, v, 4, 6, seed=85)
    fine = nz.fbm(u, v, 128, 2, seed=86)
    base = mix([142, 136, 128], [182, 176, 166], big) + (fine[..., None] - .5) * 36
    save("concrete_albedo.png", base)


def _leaf_shape(draw, cx, cy, ang, length, width, color):
    ca, sa = np.cos(ang), np.sin(ang)
    pts = []
    for i in range(13):
        t = i / 12
        w = np.sin(np.pi * t) ** 0.8 * width * (1 - 0.3 * t)
        pts.append((cx + ca * length * t - sa * w, cy + sa * length * t + ca * w))
    for i in range(12, -1, -1):
        t = i / 12
        w = -np.sin(np.pi * t) ** 0.8 * width * (1 - 0.3 * t)
        pts.append((cx + ca * length * t - sa * w, cy + sa * length * t + ca * w))
    draw.polygon(pts, fill=color)


def palm_leaf(w=512, h=512):
    rng = np.random.default_rng(90)
    img = Image.new("RGBA", (w * 2, h * 2), (60, 92, 36, 0))
    d = ImageDraw.Draw(img)
    cx, bottom, top = w, h * 2 - 8, 24
    for i in range(46):
        t = i / 45
        y = bottom - (bottom - top) * (0.06 + 0.92 * t)
        length = (w * 0.98) * (np.sin(np.pi * (0.12 + 0.8 * t)) ** 0.7)
        for side in (-1, 1):
            ang = (-np.pi / 2) + side * (np.pi / 2 - 0.55 - 0.35 * t) + rng.normal(0, 0.05)
            g = int(rng.uniform(92, 134))
            col = (int(g * rng.uniform(0.55, 0.8)), g, int(g * 0.34), 255)
            _leaf_shape(d, cx + side * 4, y + rng.normal(0, 6), ang, length * rng.uniform(0.86, 1.05),
                        rng.uniform(15, 22), col)
    d.line([(cx, bottom), (cx, top)], fill=(150, 140, 62, 255), width=14)
    img = img.resize((w, h), Image.LANCZOS)
    img.save(OUT / "palm_leaf.png", optimize=True)
    print("   palm_leaf.png")


def leaf_cluster(size=512, name="leaf_cluster.png", seed=91, base=(58, 96, 40), count=800, lw=15, ll=46):
    rng = np.random.default_rng(seed)
    img = Image.new("RGBA", (size * 2, size * 2), (*base, 0))
    d = ImageDraw.Draw(img)
    c = size
    for i in range(count):
        r = np.sqrt(rng.random()) * size * 0.88
        a = rng.uniform(0, 2 * np.pi)
        x, y = c + np.cos(a) * r, c + np.sin(a) * r * 0.92
        shade = rng.uniform(0.6, 1.35) * (0.75 + 0.35 * (i / count)) * (1.1 - 0.25 * (y / (size * 2)))
        col = tuple(int(np.clip(b * shade + rng.normal(0, 7), 0, 255)) for b in base) + (255,)
        _leaf_shape(d, x, y, a + rng.normal(0, 0.9), rng.uniform(0.7, 1.2) * ll * 2 * 0.5,
                    rng.uniform(0.7, 1.2) * lw, col)
    img = img.resize((size, size), Image.LANCZOS)
    img.save(OUT / name, optimize=True)
    print("  ", name)


def grass_blades(size=256):
    rng = np.random.default_rng(92)
    img = Image.new("RGBA", (size * 2, size * 2), (110, 116, 52, 0))
    d = ImageDraw.Draw(img)
    for _ in range(150):
        x = rng.uniform(size * 0.2, size * 1.8)
        h = rng.uniform(0.35, 0.98) * size * 2
        lean = rng.normal(0, size * 0.22)
        g = rng.uniform(96, 168)
        col = (int(g * rng.uniform(0.75, 1.05)), int(g), int(g * 0.38), 255)
        base = size * 2 - 2
        d.polygon([(x - 6, base), (x + lean * 0.35 - 3, base - h * 0.55), (x + lean, base - h),
                   (x + lean * 0.35 + 3, base - h * 0.55), (x + 6, base)], fill=col)
    img.resize((size, size), Image.LANCZOS).save(OUT / "grass_blades.png", optimize=True)
    print("   grass_blades.png")


def bark(w=256, h=512):
    u, v = nz.uv_grid(w, h)
    wob = nz.fbm(u, v, 8, 4, seed=93)
    ring = (v * 22 + wob * 0.9) % 1.0
    fibre = nz.value(u * 64, v * 12, 64, seed=94)
    base = mix([92, 70, 52], [156, 126, 94], nz.smoothstep(0.05, 0.85, ring))
    base += ((fibre - .5) * 55 + (wob - .5) * 30)[..., None]
    base = mix(base, [48, 36, 28], nz.smoothstep(0.1, 0.0, ring))
    save("bark_albedo.png", base)


def smoke(size=128):
    u, v = nz.uv_grid(size)
    r = np.hypot(u - .5, v - .5) * 2
    n = nz.fbm(u, v, 5, 5, seed=95)
    a = nz.smoothstep(1.0, 0.1, r + (n - .5) * 0.9) * (0.55 + n * 0.6)
    a *= nz.smoothstep(1.0, 0.82, r)
    shade = 205 + (n - .5) * 90
    save("smoke.png", np.dstack([shade, shade, shade, a * 255]))


def font(size, weight=800):
    f = ImageFont.truetype(str(FONT), size)
    f.set_variation_by_axes([weight])
    return f


def wave_logo(d: ImageDraw.ImageDraw, x, y, s, color, width):
    pts = [(x + s * t, y - np.sin(t * np.pi * 3) * s * 0.11 - (0.18 * s if 0.3 < t < 0.7 else 0) * np.sin((t - .3) / .4 * np.pi))
           for t in np.linspace(0, 1, 80)]
    d.line(pts, fill=color, width=width, joint="curve")


def banners():
    W, H = 1024, 192
    u, v = nz.uv_grid(W, H)
    bg = mix(mix([34, 22, 66], [232, 92, 84], nz.smoothstep(0.0, 0.75, u)), [255, 176, 76], nz.smoothstep(0.65, 1.0, u))
    img = Image.fromarray(np.clip(bg, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(img)
    for k in range(5):
        d.polygon([(820 + k * 46, 0), (846 + k * 46, 0), (776 + k * 46, H), (750 + k * 46, H)], fill=(255, 232, 200))
    d.text((40, 20), "MARÉ ALTA", font=font(112, 900), fill=(255, 246, 232))
    d.text((48, 138), "FESTIVAL  ·  CIRCUITO DA COSTA", font=font(32, 700), fill=(255, 221, 160))
    wave_logo(d, 690, 150, 130, (255, 246, 232), 9)
    img.save(OUT / "banner_festival.png", optimize=True)

    img = Image.new("RGB", (256, 512), (26, 74, 84))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, 256, 36], fill=(236, 104, 84))
    d.rectangle([0, 476, 256, 512], fill=(236, 104, 84))
    wave_logo(d, 30, 160, 196, (255, 222, 164), 16)
    tmp = Image.new("RGBA", (312, 120), (0, 0, 0, 0))
    ImageDraw.Draw(tmp).text((4, 4), "MARÉ ALTA", font=font(48, 900), fill=(255, 246, 232, 255))
    rot = tmp.rotate(90, expand=True)
    img.paste(rot, (70, 152), rot)
    img.save(OUT / "banner_flag.png", optimize=True)

    img = Image.new("RGB", (512, 128), (20, 20, 26))
    d = ImageDraw.Draw(img)
    d.text((16, 30), "MARÉ ALTA", font=font(56, 900), fill=(255, 200, 110))
    wave_logo(d, 400, 78, 96, (236, 104, 84), 8)
    d.rectangle([0, 0, 512, 10], fill=(236, 104, 84))
    d.rectangle([0, 118, 512, 128], fill=(56, 160, 164))
    img.save(OUT / "barrier_ad.png", optimize=True)

    img = Image.new("RGB", (256, 128), (248, 196, 40))
    d = ImageDraw.Draw(img)
    for k in range(3):
        x = 22 + k * 76
        d.polygon([(x, 12), (x + 40, 12), (x + 78, 64), (x + 40, 116), (x, 116), (x + 38, 64)], fill=(22, 20, 24))
    img.save(OUT / "chevron.png", optimize=True)
    print("   banners")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    asphalt(); dirt(); grass(); rock(); sand(); noises(); water(); metal(); concrete()
    palm_leaf()
    leaf_cluster()
    leaf_cluster(name="pine_cluster.png", seed=97, base=(48, 80, 44), count=2600, lw=9, ll=30, size=512)
    grass_blades(); bark(); smoke(); banners()


if __name__ == "__main__":
    main()
