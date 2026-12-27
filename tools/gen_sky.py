"""Céu de pôr do sol em HDR equirretangular (Radiance .hdr), original e procedural.

Mapeamento igual ao SKY_COORDS do Godot: u = atan2(x, -z)/2pi, v = acos(y)/pi.
    python3 tools/gen_sky.py
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

import noise as nz

ROOT = Path(__file__).resolve().parents[1]
W, H = 2048, 1024

# direção do sol (igual a SUN_DIR em scripts/world/world.gd): oeste-sudoeste, 8° de altura
SUN_AZ = np.array([-0.899, 0.437])
SUN_EL = np.radians(8.0)
SUN = np.array([np.cos(SUN_EL) * SUN_AZ[0], np.sin(SUN_EL), np.cos(SUN_EL) * SUN_AZ[1]])
SUN /= np.linalg.norm(SUN)


def mix(a, b, t):
    t = t[..., None]
    return np.asarray(a, float) * (1 - t) + np.asarray(b, float) * t


def fbm3(x, y, z, seed, octaves=5):
    """fBm sobre o plano projetado das nuvens (sem repetição visível)."""
    total, amp, norm = 0.0, 1.0, 0.0
    for o in range(octaves):
        k = 2 ** o
        total = total + amp * nz.value(x * k + z * 17.3, y * k, 512, seed + o)
        norm += amp
        amp *= 0.55
    return total / norm


def sky():
    u, v = nz.uv_grid(W, H)
    theta, phi = v * np.pi, u * 2 * np.pi
    d = np.stack([np.sin(theta) * np.sin(phi), np.cos(theta), -np.sin(theta) * np.cos(phi)], axis=-1)
    y = d[..., 1]
    hz = d[..., [0, 2]] / np.maximum(np.linalg.norm(d[..., [0, 2]], axis=-1, keepdims=True), 1e-6)
    az = hz[..., 0] * SUN_AZ[0] + hz[..., 1] * SUN_AZ[1]          # cosseno do azimute ao sol
    toward = np.clip((az + 1) / 2, 0, 1) ** 2.6
    mu = np.clip(d @ SUN, -1, 1)

    horizon = mix([0.56, 0.29, 0.42], [2.0, 0.68, 0.14], toward)
    middle = mix([0.17, 0.16, 0.42], [0.86, 0.30, 0.30], toward)
    zenith = np.array([0.030, 0.056, 0.200])
    col = mix(horizon, middle, nz.smoothstep(0.015, 0.20, y))
    col = col * (1 - nz.smoothstep(0.14, 0.72, y))[..., None] + zenith * nz.smoothstep(0.14, 0.72, y)[..., None]

    glow = (np.maximum(mu, 0) ** 90)[..., None] * [3.2, 1.55, 0.55]
    glow += (np.maximum(mu, 0) ** 9)[..., None] * [0.55, 0.22, 0.07]
    col = col + glow

    # nuvens estratocúmulos alongadas, iluminadas por baixo
    proj = 1.0 / (np.maximum(y, 0) + 0.10)
    px, pz = d[..., 0] * proj, d[..., 2] * proj
    warp = fbm3(px * 0.9, pz * 0.9, pz * 0, 11, 3)
    n1 = fbm3(px * 1.15 + warp * 1.4, pz * 2.7 + warp * 0.9, px * 0, 21, 6)
    cover = nz.smoothstep(0.505, 0.69, n1) * nz.smoothstep(0.012, 0.07, y) * (1 - 0.55 * nz.smoothstep(0.45, 0.9, y))
    thick = nz.smoothstep(0.60, 0.80, n1)
    lit = mix([0.60, 0.30, 0.40], [2.6, 0.92, 0.33], toward)
    shade = mix([0.14, 0.11, 0.24], [0.42, 0.14, 0.17], toward)
    cloud = mix(lit, shade, thick * 0.85)
    cloud += (np.maximum(mu, 0) ** 30)[..., None] * (1 - thick[..., None]) * [3.0, 1.4, 0.5]
    col = col * (1 - cover[..., None] * 0.94) + cloud * cover[..., None] * 0.94

    # cirros altos e finos
    n2 = fbm3(px * 0.55 + warp, pz * 3.0 + warp * 1.6, px * 0, 33, 5)
    cirrus = nz.smoothstep(0.52, 0.80, n2) * nz.smoothstep(0.10, 0.28, y) * 0.42
    col = col * (1 - cirrus[..., None]) + mix([0.62, 0.40, 0.62], [1.7, 0.78, 0.55], toward) * cirrus[..., None]

    # disco do sol, parcialmente velado pelas nuvens
    ang = np.arccos(mu)
    disk = nz.smoothstep(0.021, 0.015, ang) * (1 - cover * 0.75)
    col = col + disk[..., None] * [70.0, 34.0, 11.0]

    # abaixo do horizonte: mar escuro refletindo o céu, com trilha do sol
    below = nz.smoothstep(0.004, -0.004, y)
    depth = nz.smoothstep(0.0, -0.35, y)
    sea = horizon * 0.34 + [0.02, 0.05, 0.07]
    sea = sea * (1 - depth[..., None]) + np.array([0.030, 0.050, 0.065]) * depth[..., None]
    ripple = nz.value(phi * 40, np.log(np.maximum(-y, 1e-4)) * 26, 251, 41)
    streak = np.clip(toward, 0, 1) ** 24 * nz.smoothstep(0.45, 0.85, ripple) * (1 - depth)
    sea = sea + streak[..., None] * [3.0, 1.35, 0.45]
    col = col * (1 - below[..., None]) + sea * below[..., None]
    return np.maximum(col, 0).astype(np.float32)


def write_hdr(path: Path, rgb: np.ndarray) -> None:
    h, w, _ = rgb.shape
    m = rgb.max(axis=2)
    mant, exp = np.frexp(m)
    scale = np.where(m > 1e-32, mant * 256.0 / np.maximum(m, 1e-32), 0.0)
    out = np.zeros((h, w, 4), np.uint8)
    out[..., :3] = np.clip(rgb * scale[..., None], 0, 255).astype(np.uint8)
    out[..., 3] = np.where(m > 1e-32, exp + 128, 0).astype(np.uint8)
    if out[0, 0, 0] == 2 and out[0, 0, 1] == 2:   # evitaria ser lido como RLE
        out[0, 0, 0] = 3
    with open(path, "wb") as f:
        f.write(f"#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n-Y {h} +X {w}\n".encode())
        f.write(out.tobytes())


if __name__ == "__main__":
    out = ROOT / "assets" / "sky" / "sunset.hdr"
    out.parent.mkdir(parents=True, exist_ok=True)
    img = sky()
    write_hdr(out, img)
    from PIL import Image
    prev = img / (img + 1.0)
    Image.fromarray((np.clip(prev, 0, 1) ** (1 / 2.2) * 255).astype(np.uint8)).resize((1024, 512)).save("/tmp/sky_preview.png")
    print("ok", out, out.stat().st_size // 1024, "KB, max", float(img.max()))
