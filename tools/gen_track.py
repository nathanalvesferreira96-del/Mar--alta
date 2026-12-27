"""Traçado do circuito da costa (2,5 km, sentido horário, mar ao sul/oeste).

Gera assets/data/track.json, usado pelos geradores de malha e pelo jogo
(superfície sob cada roda, minimapa, piloto automático, voltas).
    python3 tools/gen_track.py
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter1d

ROOT = Path(__file__).resolve().parents[1]
LENGTH = 2500.0
SPACING = 2.0

# (x, z, altura). -Z é o norte; o sol se põe a oeste-sudoeste.
CONTROL = [
    (250, 170, 5.0), (100, 178, 5.0), (-60, 182, 5.4), (-220, 170, 6.0), (-360, 138, 8.2),
    (-438, 60, 12.0), (-430, -40, 16.0), (-362, -100, 19.0), (-262, -112, 20.0), (-182, -170, 22.0),
    (-80, -200, 21.8), (30, -170, 19.0), (130, -210, 17.0), (250, -220, 15.0), (362, -180, 13.0),
    (420, -90, 10.5), (362, -30, 9.2), (302, 12, 8.2), (330, 72, 7.0), (420, 112, 6.0), (398, 164, 5.2),
]


def catmull_rom(points: np.ndarray, per_segment: int = 240) -> np.ndarray:
    """Catmull-Rom centrípeta fechada; devolve (M,3) e o índice de cada ponto de controle."""
    out = []
    n = len(points)
    for i in range(n):
        p0, p1, p2, p3 = (points[(i + k - 1) % n] for k in range(4))
        t0 = 0.0
        t1 = t0 + np.linalg.norm(p1 - p0) ** 0.5
        t2 = t1 + np.linalg.norm(p2 - p1) ** 0.5
        t3 = t2 + np.linalg.norm(p3 - p2) ** 0.5
        t = np.linspace(t1, t2, per_segment, endpoint=False)[:, None]
        a1 = (t1 - t) / (t1 - t0) * p0 + (t - t0) / (t1 - t0) * p1
        a2 = (t2 - t) / (t2 - t1) * p1 + (t - t1) / (t2 - t1) * p2
        a3 = (t3 - t) / (t3 - t2) * p2 + (t - t2) / (t3 - t2) * p3
        b1 = (t2 - t) / (t2 - t0) * a1 + (t - t0) / (t2 - t0) * a2
        b2 = (t3 - t) / (t3 - t1) * a2 + (t - t1) / (t3 - t1) * a3
        out.append((t2 - t) / (t2 - t1) * b1 + (t - t1) / (t2 - t1) * b2)
    return np.concatenate(out)


def build() -> dict:
    ctrl = np.array([(x, y, z) for x, z, y in CONTROL], float)
    scale = 1.0
    for _ in range(4):
        pts = catmull_rom(ctrl * [scale, 1.0, scale])
        seg = np.linalg.norm(np.diff(np.vstack([pts, pts[:1]]), axis=0), axis=1)
        scale *= LENGTH / seg.sum()
    pts = catmull_rom(ctrl * [scale, 1.0, scale])
    closed = np.vstack([pts, pts[:1]])
    cum = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(closed, axis=0), axis=1))])
    total = cum[-1]
    n = int(round(LENGTH / SPACING))
    s = np.arange(n) * (total / n)
    sample = np.stack([np.interp(s, cum, closed[:, k]) for k in range(3)], axis=1)
    sample[:, 1] = gaussian_filter1d(sample[:, 1], 8, mode="wrap")
    spacing = total / n

    tan = np.roll(sample, -1, 0) - np.roll(sample, 1, 0)
    tan /= np.linalg.norm(tan, axis=1, keepdims=True)
    heading = np.unwrap(np.arctan2(tan[:, 2], tan[:, 0]))
    dh = np.diff(np.concatenate([heading, [heading[0] + 2 * np.pi * np.round((heading[-1] - heading[0]) / (2 * np.pi))]]))
    curv = gaussian_filter1d((dh + np.roll(dh, 1)) / 2 / spacing, 4, mode="wrap")   # >0 = curva à direita

    ctrl_s = [float(s[np.argmin(np.linalg.norm(sample - c * [scale, 1, scale], axis=1))]) for c in ctrl]
    dirt_start, dirt_end = ctrl_s[9] + 24.0, ctrl_s[13] - 4.0
    dirt = ((s >= dirt_start) & (s <= dirt_end)).astype(float)
    dirt_soft = np.clip(gaussian_filter1d(dirt, 4, mode="wrap"), 0, 1)

    half = 5.6 - 1.0 * gaussian_filter1d(dirt, 8, mode="wrap")
    bank = gaussian_filter1d(np.clip(curv * 5.5, -0.075, 0.075), 10, mode="wrap")

    # guard-rail: lado do mar (esquerda) na costa e no promontório; fora das curvas fechadas
    coast = (s >= ctrl_s[18]) | (s <= ctrl_s[8])
    sharp = np.abs(curv) > 1 / 95
    sharp = gaussian_filter1d(sharp.astype(float), 6, mode="wrap") > 0.25
    rail_l = coast | (sharp & (curv > 0))
    rail_r = sharp & (curv < 0)

    def tidy(flags: np.ndarray) -> np.ndarray:
        flags = flags.copy()
        for value, minimum in ((False, 8), (True, 10)):   # fecha buracos, remove toquinhos
            run_start = None
            doubled = np.concatenate([flags, flags])
            for i, f in enumerate(doubled):
                if f == value and run_start is None:
                    run_start = i
                elif f != value and run_start is not None:
                    if run_start > 0 and i - run_start < minimum:
                        for j in range(run_start, i):
                            flags[j % len(flags)] = not value
                    run_start = None
        return flags

    r = lambda a, d=4: [round(float(v), d) for v in a]
    return {
        "length": float(total), "spacing": float(spacing), "count": n, "scale": float(scale),
        "x": r(sample[:, 0], 3), "y": r(sample[:, 1], 3), "z": r(sample[:, 2], 3),
        "tx": r(tan[:, 0]), "ty": r(tan[:, 1]), "tz": r(tan[:, 2]),
        "half_width": r(half, 3), "bank": r(bank, 5), "curvature": r(curv, 5),
        "dirt": r(dirt_soft, 3),
        "rail_left": [int(v) for v in tidy(rail_l)], "rail_right": [int(v) for v in tidy(rail_r)],
        "dirt_range": [float(dirt_start), float(dirt_end)],
        "spawn_s": float(total - 14.0),
        "control_s": [round(v, 1) for v in ctrl_s],
    }


def main() -> None:
    data = build()
    out = ROOT / "assets" / "data" / "track.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, separators=(",", ":")))
    x, y, z = (np.array(data[k]) for k in "xyz")
    p = np.stack([x, y, z], 1)
    d = np.linalg.norm(p[:, None, :] - p[None, :, :], axis=2)
    i = np.arange(len(p))
    gap = np.abs(i[:, None] - i[None, :])
    gap = np.minimum(gap, len(p) - gap)
    near = d[gap > 40].min()
    grade = np.abs(np.diff(y)).max() / data["spacing"]
    curv = np.abs(np.array(data["curvature"]))
    print(f"comprimento {data['length']:.1f} m | terra {data['dirt_range']} | menor raio {1 / curv.max():.0f} m")
    print(f"menor distância entre trechos distintos {near:.1f} m | rampa máx {grade * 100:.1f}%")
    print("x", x.min(), x.max(), "z", z.min(), z.max())


if __name__ == "__main__":
    main()
