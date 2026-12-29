"""Campos de distância (SDF) em numpy: primitivas, união suave, grade e pontos.

Cada primitiva tem caixa envolvente, então só é calculada onde importa.
"""
from __future__ import annotations

import numpy as np
from skimage.measure import marching_cubes

FAR = 0.06  # valor inicial: bem fora de qualquer superfície


class Prim:
    def __init__(self, fn, lo, hi, k=0.01, tag="", bone="", sub=False):
        self.fn, self.k, self.tag, self.bone, self.sub = fn, k, tag, bone, sub
        self.lo, self.hi = np.asarray(lo, float), np.asarray(hi, float)


def _length(x, y, z):
    return np.sqrt(x * x + y * y + z * z)


def sphere(c, r, **kw):
    cx, cy, cz = c
    return Prim(lambda x, y, z: _length(x - cx, y - cy, z - cz) - r, np.subtract(c, r), np.add(c, r), **kw)


def round_cone(a, b, ra, rb, **kw):
    """Cápsula com raios diferentes nas pontas (fórmula de Inigo Quilez)."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    ba = b - a
    l2 = float(ba @ ba)
    rr = ra - rb
    a2 = max(l2 - rr * rr, 1e-12)
    il2 = 1.0 / l2

    def fn(x, y, z):
        px, py, pz = x - a[0], y - a[1], z - a[2]
        t = px * ba[0] + py * ba[1] + pz * ba[2]
        s = t - l2
        x2 = (px * l2 - ba[0] * t) ** 2 + (py * l2 - ba[1] * t) ** 2 + (pz * l2 - ba[2] * t) ** 2
        y2, z2 = t * t * l2, s * s * l2
        k = np.sign(rr) * rr * rr * x2
        end_b = np.sign(s) * a2 * z2 > k
        end_a = np.sign(t) * a2 * y2 < k
        side = (np.sqrt(np.maximum(x2 * a2 * il2, 0.0)) + t * rr) * il2 - ra
        return np.where(end_b, np.sqrt(x2 + z2) * il2 - rb, np.where(end_a, np.sqrt(x2 + y2) * il2 - ra, side))

    r = max(ra, rb)
    return Prim(fn, np.minimum(a, b) - r, np.maximum(a, b) + r, **kw)


def chain(points, radii, **kw):
    """Sequência de cápsulas: devolve uma lista de primitivas."""
    return [round_cone(points[i], points[i + 1], radii[i], radii[i + 1], **kw) for i in range(len(points) - 1)]


def ellipsoid(c, r, **kw):
    cx, cy, cz = c
    rx, ry, rz = r

    def fn(x, y, z):
        px, py, pz = x - cx, y - cy, z - cz
        k0 = _length(px / rx, py / ry, pz / rz)
        k1 = _length(px / (rx * rx), py / (ry * ry), pz / (rz * rz))
        return k0 * (k0 - 1.0) / np.maximum(k1, 1e-9)

    return Prim(fn, np.subtract(c, r), np.add(c, r), **kw)


def rbox(c, half, radius, axes=None, **kw):
    """Caixa arredondada; `axes` = três vetores ortonormais (x, y, z locais)."""
    c = np.asarray(c, float)
    half = np.asarray(half, float)
    m = np.eye(3) if axes is None else np.array(axes, float)

    def fn(x, y, z):
        px, py, pz = x - c[0], y - c[1], z - c[2]
        qx = np.abs(px * m[0, 0] + py * m[0, 1] + pz * m[0, 2]) - (half[0] - radius)
        qy = np.abs(px * m[1, 0] + py * m[1, 1] + pz * m[1, 2]) - (half[1] - radius)
        qz = np.abs(px * m[2, 0] + py * m[2, 1] + pz * m[2, 2]) - (half[2] - radius)
        outside = _length(np.maximum(qx, 0), np.maximum(qy, 0), np.maximum(qz, 0))
        return outside + np.minimum(np.maximum(qx, np.maximum(qy, qz)), 0) - radius

    reach = np.abs(m.T) @ half
    return Prim(fn, c - reach, c + reach, **kw)


def custom(fn, lo, hi, **kw):
    return Prim(fn, lo, hi, **kw)


def smin(a, b, k):
    if k <= 0.0:
        return np.minimum(a, b)
    h = np.maximum(k - np.abs(a - b), 0.0) / k
    return np.minimum(a, b) - h * h * k * 0.25


def smax(a, b, k):
    return -smin(-a, -b, k)


def _combine(d, p, value):
    return smax(d, -value, p.k) if p.sub else smin(d, value, p.k)


def eval_points(prims, pts, margin=0.02, chunk=1_500_000):
    """Valor do campo em uma lista de pontos (N,3)."""
    out = np.empty(len(pts), np.float32)
    for start in range(0, len(pts), chunk):
        q = pts[start:start + chunk].astype(np.float32)
        d = np.full(len(q), FAR, np.float32)
        for p in prims:
            reach = p.k + margin
            near = np.all((q >= p.lo - reach) & (q <= p.hi + reach), axis=1)
            if near.any():
                s = q[near]
                d[near] = _combine(d[near], p, p.fn(s[:, 0], s[:, 1], s[:, 2]).astype(np.float32))
        out[start:start + chunk] = d
    return out


def gradient(prims, pts, eps=4e-4):
    """Normal do campo (diferenças em tetraedro: 4 avaliações)."""
    g = np.zeros((len(pts), 3), np.float32)
    for k in ((1, -1, -1), (-1, -1, 1), (-1, 1, -1), (1, 1, 1)):
        k = np.array(k, np.float32)
        g += k * eval_points(prims, pts + k * eps)[:, None]
    length = np.linalg.norm(g, axis=1, keepdims=True)
    return g / np.maximum(length, 1e-12)


def nearest_prim(prims, pts, chunk=1_500_000):
    """Índice da primitiva (somativa) mais próxima de cada ponto."""
    out = np.zeros(len(pts), np.int16)
    for start in range(0, len(pts), chunk):
        q = pts[start:start + chunk].astype(np.float32)
        best = np.full(len(q), 1e9, np.float32)
        index = np.zeros(len(q), np.int16)
        for i, p in enumerate(prims):
            if p.sub:
                continue
            near = np.all((q >= p.lo - 0.02) & (q <= p.hi + 0.02), axis=1)
            if near.any():
                s = q[near]
                value = p.fn(s[:, 0], s[:, 1], s[:, 2]).astype(np.float32)
                sel = np.flatnonzero(near)
                better = value < best[sel]
                best[sel[better]] = value[better]
                index[sel[better]] = i
        out[start:start + chunk] = index
    return out


def mesh(prims, step, pad=0.012):
    """Malha (vértices, triângulos) da superfície zero, com faces para fora."""
    lo = np.min([p.lo for p in prims if not p.sub], axis=0) - pad
    hi = np.max([p.hi for p in prims if not p.sub], axis=0) + pad
    axes = [np.arange(lo[i], hi[i] + step, step, dtype=np.float32) for i in range(3)]
    grid = np.full([len(a) for a in axes], FAR, np.float32)
    for p in prims:
        reach = p.k + 3 * step + 0.004
        ranges = [slice(*np.searchsorted(axes[i], (p.lo[i] - reach, p.hi[i] + reach))) for i in range(3)]
        x, y, z = (axes[i][ranges[i]] for i in range(3))
        if min(len(x), len(y), len(z)) == 0:
            continue
        value = p.fn(x[:, None, None], y[None, :, None], z[None, None, :]).astype(np.float32)
        sub = tuple(ranges)
        grid[sub] = _combine(grid[sub], p, value)
    verts, faces, _, _ = marching_cubes(grid, level=0.0, spacing=(step, step, step), allow_degenerate=False)
    verts = verts + lo
    tri = verts[faces]
    volume = np.einsum("ij,ij->", tri[:, 0], np.cross(tri[:, 1], tri[:, 2])) / 6.0
    if volume < 0:
        faces = faces[:, ::-1]
    return verts.astype(np.float32), faces.astype(np.int64)
