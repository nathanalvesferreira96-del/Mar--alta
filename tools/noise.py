"""Ruído de valor e Worley, periódicos, em numpy (para texturas repetíveis)."""
from __future__ import annotations

import numpy as np


def value(x: np.ndarray, y: np.ndarray, period: int, seed: int = 0) -> np.ndarray:
    """Ruído de valor em [0,1], periódico a cada `period` unidades."""
    lattice = np.random.default_rng(seed).random((period, period), dtype=np.float64)
    xi, yi = np.floor(x).astype(np.int64), np.floor(y).astype(np.int64)
    xf, yf = x - xi, y - yi
    xf = xf * xf * xf * (xf * (xf * 6 - 15) + 10)
    yf = yf * yf * yf * (yf * (yf * 6 - 15) + 10)
    x0, x1, y0, y1 = xi % period, (xi + 1) % period, yi % period, (yi + 1) % period
    top = lattice[y0, x0] * (1 - xf) + lattice[y0, x1] * xf
    bot = lattice[y1, x0] * (1 - xf) + lattice[y1, x1] * xf
    return top * (1 - yf) + bot * yf


def fbm(u: np.ndarray, v: np.ndarray, base: int, octaves: int, seed: int = 0,
        gain: float = 0.5) -> np.ndarray:
    """fBm em coordenadas [0,1) repetíveis; `base` = células na primeira oitava."""
    total, amp, norm = np.zeros_like(u, np.float64), 1.0, 0.0
    for o in range(octaves):
        cells = base * (2 ** o)
        total += amp * value(u * cells, v * cells, cells, seed + o * 101)
        norm += amp
        amp *= gain
    return total / norm


def worley(u: np.ndarray, v: np.ndarray, cells: int, seed: int = 0):
    """Distâncias F1 e F2 e um valor aleatório da célula mais próxima (periódico)."""
    rng = np.random.default_rng(seed)
    jitter = rng.random((cells, cells, 2))
    ident = rng.random((cells, cells))
    x, y = u * cells, v * cells
    xi, yi = np.floor(x).astype(np.int64), np.floor(y).astype(np.int64)
    f1 = np.full(x.shape, 9.0)
    f2 = np.full(x.shape, 9.0)
    val = np.zeros(x.shape)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            cx, cy = xi + dx, yi + dy
            j = jitter[cy % cells, cx % cells]
            d = np.hypot(cx + j[..., 0] - x, cy + j[..., 1] - y)
            closer = d < f1
            f2 = np.where(closer, f1, np.minimum(f2, d))
            val = np.where(closer, ident[cy % cells, cx % cells], val)
            f1 = np.where(closer, d, f1)
    return f1, f2, val


def smoothstep(a: float, b: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def uv_grid(w: int, h: int | None = None):
    h = h or w
    u, v = np.meshgrid((np.arange(w) + 0.5) / w, (np.arange(h) + 0.5) / h)
    return u, v
