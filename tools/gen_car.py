"""Cupê original do festival: carroceria por seções (loft), cabine, interior e rodas.

Saídas: assets/models/car.glb e assets/textures/car_decals.png
    python3 tools/gen_car.py

Frente do carro em -Z, +X à direita, origem no chão entre os eixos.
Cor de vértice R = quanto a região suja (usada pelo shader da lataria).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.interpolate import PchipInterpolator

from glb import GLB, MeshBuilder, vertex_normals

ROOT = Path(__file__).resolve().parents[1]

AXLE_Z = 1.35        # eixo dianteiro em -AXLE_Z, traseiro em +AXLE_Z
TRACK_X = 0.80
WHEEL_R = 0.34
ARCH_R = 0.42
DRIVER_X = -0.38
STEER_POS = np.array([DRIVER_X, 0.80, -0.13])
STEER_TILT = np.radians(22.0)
CABIN = (-0.70, 1.22)

_Z = [-2.20, -2.12, -1.90, -1.60, -1.35, -1.05, -0.72, -0.30, 0.30, 0.80, 1.10, 1.35, 1.60, 1.90, 2.08, 2.16]
_W = [0.74, 0.83, 0.90, 0.935, 0.955, 0.925, 0.915, 0.90, 0.90, 0.915, 0.935, 0.96, 0.945, 0.915, 0.88, 0.83]
_YF = [0.24, 0.19, 0.17, 0.17, 0.17, 0.17, 0.17, 0.17, 0.17, 0.17, 0.17, 0.17, 0.19, 0.24, 0.30, 0.36]
_YB = [0.52, 0.58, 0.66, 0.74, 0.80, 0.82, 0.86, 0.87, 0.88, 0.89, 0.92, 0.95, 0.94, 0.93, 0.90, 0.84]
_YT = [0.56, 0.63, 0.72, 0.79, 0.84, 0.87, 0.91, 0.92, 0.92, 0.93, 0.95, 0.97, 0.98, 0.99, 0.97, 0.90]
width = PchipInterpolator(_Z, _W)
floor_y = PchipInterpolator(_Z, _YF)
belt_y = PchipInterpolator(_Z, _YB)
top_y = PchipInterpolator(_Z, _YT)

_ZG = [-0.78, -0.55, -0.30, -0.10, 0.15, 0.50, 0.85, 1.15, 1.45]
roof_y = PchipInterpolator(_ZG, [0.885, 1.04, 1.18, 1.26, 1.295, 1.285, 1.215, 1.095, 0.975])
glass_w = PchipInterpolator(_ZG, [0.80, 0.80, 0.80, 0.80, 0.80, 0.79, 0.76, 0.70, 0.62])


def unit(v):
    v = np.asarray(v, float)
    return v / np.linalg.norm(v)


def arch(z):
    for za in (-AXLE_Z, AXLE_Z):
        d = abs(z - za)
        if d < ARCH_R:
            return WHEEL_R + np.sqrt(ARCH_R ** 2 - d ** 2)
    return 0.0


def body_half(z):
    """Meia seção, do centro do assoalho ao centro do teto/capô. O ponto 7 (vinco) repete."""
    w, yf, yb, yt = float(width(z)), float(floor_y(z)), float(belt_y(z)), float(top_y(z))
    a = arch(z)
    mid = (yf + yb) / 2 + 0.06
    pts = [(0.0, yf), (0.62 * w, yf), (0.66 * w, max(yf + 0.004, a)), (0.93 * w, max(yf + 0.06, a)),
           (0.975 * w, max(yf + 0.20, a + 0.008)), (w, max(mid, a + 0.016)),
           (0.995 * w, max(yb - 0.07, a + 0.022)), (0.935 * w, yb), (0.935 * w, yb),
           (0.78 * w, yb + 0.75 * (yt - yb)), (0.44 * w, yt), (0.0, yt + 0.008)]
    return pts


def glass_half(z):
    wg, yb, yr = float(glass_w(z)), float(belt_y(z)), float(roof_y(z))
    h = max(yr - yb, 0.004)
    return [(wg, yb - 0.012), (wg * 0.955, yb + h * 0.45), (wg * 0.835, yb + h * 0.86),
            (wg * 0.775, yb + h * 0.925), (wg * 0.55, yr - h * 0.02), (0.0, yr)]


def dirt_weight(p):
    y, z = p[:, 1], p[:, 2]
    w = np.clip((0.72 - y) / 0.45, 0, 1)
    w += 0.55 * np.exp(-((z - (-AXLE_Z + 0.55)) / 0.3) ** 2) * (y < 0.9)
    w += 0.55 * np.exp(-((z - (AXLE_Z + 0.50)) / 0.35) ** 2) * (y < 0.95)
    w += 0.45 * np.clip((z - 2.0) / 0.15, 0, 1)
    return np.clip(w, 0, 1)


def colors(p, weight=None):
    w = dirt_weight(p) if weight is None else np.full(len(p), weight)
    return np.stack([w, np.zeros_like(w), np.zeros_like(w), np.ones_like(w)], 1)


# Para gastar poucas draw calls, quase tudo vai numa única superfície ("shell") e cada vértice
# leva a cor (sRGB), o metálico, a rugosidade, o verniz e se recebe a pintura da equipe.
# nome: (cor sRGB, metálico, rugosidade, verniz, pintura)
SHELL = {
    "paint": ((0.0, 0.34, 0.39), 0.55, 0.30, 1.0, 1.0),
    "accent": ((0.94, 0.34, 0.22), 0.2, 0.34, 1.0, 0.0),
    "trim": ((0.085, 0.092, 0.105), 0.0, 0.42, 0.25, 0.0),
    "chrome": ((0.75, 0.75, 0.77), 1.0, 0.16, 0.0, 0.0),
    "interior": ((0.13, 0.135, 0.15), 0.0, 0.85, 0.0, 0.0),
    "seat": ((0.17, 0.175, 0.19), 0.0, 0.72, 0.0, 0.0),
    "leather": ((0.10, 0.09, 0.095), 0.0, 0.5, 0.0, 0.0),
    "mirror": ((0.62, 0.68, 0.72), 1.0, 0.04, 0.0, 0.0),
    "tire": ((0.11, 0.105, 0.10), 0.0, 0.85, 0.0, 0.0),
    "tread": ((0.05, 0.05, 0.05), 0.0, 0.92, 0.0, 0.0),
    "rim": ((0.34, 0.36, 0.39), 0.85, 0.30, 0.5, 0.0),
    "lip": ((0.72, 0.73, 0.75), 1.0, 0.20, 0.3, 0.0),
    "disc": ((0.55, 0.53, 0.50), 0.9, 0.45, 0.0, 0.0),
    "caliper": ((0.90, 0.28, 0.16), 0.3, 0.34, 0.6, 0.0),
}
LIGHTS = {"headlight": ((0.85, 0.90, 0.95), 0.0), "taillight": ((0.45, 0.04, 0.04), 1.0),
          "reverse": ((0.75, 0.75, 0.76), 2.0)}


class Parts:
    """Um MeshBuilder por superfície final: shell, lights, decal e glass."""

    def __init__(self) -> None:
        self.b: dict[str, MeshBuilder] = {}

    def add(self, name, pos, idx, uv=None, nrm=None, dirt=None):
        pos = np.asarray(pos, float).reshape(-1, 3)
        n = len(pos)
        col = colors(pos, dirt)
        uv2 = None
        if name in SHELL:
            rgb, metal, rough, coat, livery = SHELL[name]
            col[:, 3] = col[:, 0]  # peso da sujeira passa para o alfa
            col[:, :3] = rgb
            uv, uv2, group = np.tile((metal, rough), (n, 1)), np.tile((coat, livery), (n, 1)), "shell"
        elif name in LIGHTS:
            rgb, kind = LIGHTS[name]
            col[:, :3], col[:, 3] = rgb, 1.0
            uv, uv2, group = None, np.tile((kind, 0.0), (n, 1)), "lights"
        elif name in ("screen", "plate"):
            col[:] = 1.0
            uv2, group = np.tile((1.0 if name == "screen" else 0.0, 0.0), (n, 1)), "decal"
        else:
            group = name
        self.b.setdefault(group, MeshBuilder()).add(pos, idx, uv, uv2, col, nrm)

    def quad(self, name, a, b, c, d, normal, uv=None, dirt=None):
        """Quadrilátero a-b-c-d virado para `normal`."""
        pts = np.array([a, b, c, d], float)
        idx = [0, 1, 2, 0, 2, 3]
        if np.dot(np.cross(pts[1] - pts[0], pts[2] - pts[0]), normal) < 0:
            idx = [0, 2, 1, 0, 3, 2]
        self.add(name, pts, idx, uv, nrm=[unit(normal)] * 4, dirt=dirt)


def loft(parts, z_list, half_fn, material_of, closed=True, lining=None):
    """Loft simétrico. material_of(z_meio, segmento) devolve o material ou None (vazio)."""
    halves = [half_fn(z) for z in z_list]
    n_half = len(halves[0])
    half_index = list(range(n_half)) + list(range(n_half - 2, 0 if closed else -1, -1))
    mirror = [False] * n_half + [True] * (len(half_index) - n_half)
    ring = len(half_index)
    pos = np.array([[(-h[k][0] if m else h[k][0], h[k][1], z) for k, m in zip(half_index, mirror)]
                    for h, z in zip(halves, z_list)])
    cols = ring if closed else ring - 1
    quads = []
    for i in range(len(z_list) - 1):
        for j in range(cols):
            j2 = (j + 1) % ring
            a, b = half_index[j], half_index[j2]
            if np.allclose(halves[i][a], halves[i][b]) and np.allclose(halves[i + 1][a], halves[i + 1][b]):
                continue
            quads.append((i, j, j2, min(a, b)))

    def vid(i, j):
        return i * ring + j

    flat = pos.reshape(-1, 3)
    tris = []
    for i, j, j2, _ in quads:
        a, b, d, e = vid(i, j), vid(i, j2), vid(i + 1, j), vid(i + 1, j2)
        tris.append([a, d, b, b, d, e])
    tris = np.array(tris)
    # orienta para fora usando um quadrilátero da lateral direita
    mid = len(z_list) // 2
    probe = next(k for k, q in enumerate(quads) if q[0] == mid and q[1] == min(4, n_half - 2) - (0 if closed else 2))
    a, d, b = flat[tris[probe][:3]]
    if np.cross(d - a, b - a)[0] < 0:
        tris = tris[:, [0, 2, 1, 3, 5, 4]]
    normals = vertex_normals(flat.astype(np.float32), tris.ravel())
    for (i, j, j2, seg), t in zip(quads, tris):
        zc = (z_list[i] + z_list[i + 1]) / 2
        mat = material_of(zc, seg)
        if mat is None:
            continue
        used, local = np.unique(t, return_inverse=True)
        parts.add(mat, flat[used], local, nrm=normals[used])
        if lining and mat != "glass":
            inner = flat[used] - normals[used] * 0.018
            parts.add(lining, inner, local.reshape(-1, 3)[:, [0, 2, 1]].ravel(), nrm=-normals[used])
    return pos


def stations(lo, hi, step, extra):
    z = list(np.arange(lo, hi, step)) + [hi] + list(extra)
    z = sorted(set(round(float(v), 4) for v in z if lo - 1e-6 <= v <= hi + 1e-6))
    out = [z[0]]
    for v in z[1:]:
        if v - out[-1] > 0.012:
            out.append(v)
    out[-1] = hi
    return out


def end_cap(parts, ring_pts, z, direction, material):
    pts = []
    for p in ring_pts:
        if not pts or np.linalg.norm(p - pts[-1]) > 1e-4:
            pts.append(p)
    pts = np.array(pts)
    center = pts.mean(0)
    all_pts = np.vstack([pts, center])
    idx = []
    n = len(pts)
    for k in range(n):
        tri = [k, (k + 1) % n, n]
        a, b, c = all_pts[tri]
        if np.cross(b - a, c - a)[2] * direction < 0:
            tri = [tri[0], tri[2], tri[1]]
        idx.extend(tri)
    parts.add(material, all_pts, idx, nrm=[(0, 0, direction)] * len(all_pts))


def superellipsoid(parts, name, center, half, e=0.35, rot_x=0.0, nu=18, nv=10, dirt=0.0):
    def sp(v, p):
        return np.sign(v) * np.abs(v) ** p

    u = np.linspace(-np.pi, np.pi, nu + 1)
    v = np.linspace(-np.pi / 2, np.pi / 2, nv + 1)
    uu, vv = np.meshgrid(u, v)
    p = np.stack([half[0] * sp(np.cos(vv), e) * sp(np.cos(uu), e), half[1] * sp(np.sin(vv), e),
                  half[2] * sp(np.cos(vv), e) * sp(np.sin(uu), e)], -1).reshape(-1, 3)
    c, s = np.cos(rot_x), np.sin(rot_x)
    p = p @ np.array([[1, 0, 0], [0, c, s], [0, -s, c]])
    idx = []
    for r in range(nv):
        for k in range(nu):
            a = r * (nu + 1) + k
            idx.extend([a, a + nu + 1, a + 1, a + 1, a + nu + 1, a + nu + 2])
    idx = np.array(idx).reshape(-1, 3)
    center = np.asarray(center, float)
    tri = idx[len(idx) // 2]
    a, b, c_ = p[tri]
    if np.dot(np.cross(b - a, c_ - a), (a + b + c_) / 3) < 0:
        idx = idx[:, [0, 2, 1]]
    parts.add(name, p + center, idx.ravel(), dirt=dirt)


def box(parts, name, center, size, rot_x=0.0, rot_z=0.0, dirt=0.0):
    h = np.asarray(size, float) / 2
    center = np.asarray(center, float)
    cx, sx, cz, sz = np.cos(rot_x), np.sin(rot_x), np.cos(rot_z), np.sin(rot_z)
    rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    rot = rz @ rx
    for axis in range(3):
        for sign in (-1, 1):
            u, v = [k for k in range(3) if k != axis]
            corners = []
            for su, sv in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                p = np.zeros(3)
                p[axis], p[u], p[v] = sign * h[axis], su * h[u], sv * h[v]
                corners.append(center + rot @ p)
            normal = np.zeros(3)
            normal[axis] = sign
            parts.quad(name, *corners, rot @ normal, uv=((0, 1), (1, 1), (1, 0), (0, 0)), dirt=dirt)


def lathe(parts, name, profile, segments=28, center=(0, 0, 0), dirt=1.0, outward=True):
    """Revolução em torno de X. profile: lista de (x, raio)."""
    theta = np.linspace(0, 2 * np.pi, segments + 1)
    for (x0, r0), (x1, r1) in zip(profile[:-1], profile[1:]):
        pos = np.array([(x, r * np.cos(t), r * np.sin(t)) for x, r in ((x0, r0), (x1, r1)) for t in theta])
        d = unit((x1 - x0, r1 - r0, 0))
        nx, nr = -d[1], d[0]          # perpendicular ao perfil
        if not outward:
            nx, nr = -nx, -nr
        nrm = np.array([(nx, nr * np.cos(t), nr * np.sin(t)) for _ in range(2) for t in theta])
        idx = []
        for k in range(segments):
            a, b, c, e = k, k + 1, k + segments + 1, k + segments + 2
            tri = [a, c, b, b, c, e]
            p0, p1, p2 = pos[tri[0]], pos[tri[1]], pos[tri[2]]
            if np.dot(np.cross(p1 - p0, p2 - p0), nrm[a]) < 0:
                tri = [a, b, c, b, e, c]
            idx.extend(tri)
        parts.add(name, pos + center, idx, nrm=nrm, dirt=dirt)


def screen_quad(parts, center, w, h, rot_x, rect):
    c = np.asarray(center, float)
    up = np.array([0.0, np.cos(rot_x), np.sin(rot_x)]) * h / 2
    right = np.array([w / 2, 0.0, 0.0])
    u0, v0, u1, v1 = rect
    normal = unit(np.cross(right, up))
    box(parts, "trim", c - normal * 0.008, (w + 0.02, h + 0.02, 0.012), rot_x=rot_x)
    parts.quad("screen", c - right - up, c + right - up, c + right + up, c - right + up, normal,
               uv=((u0, v1), (u1, v1), (u1, v0), (u0, v0)), dirt=0.0)


def interior(parts):
    z0, z1 = CABIN
    parts.quad("interior", (-0.84, 0.25, z0 - 0.05), (0.84, 0.25, z0 - 0.05), (0.84, 0.25, z1), (-0.84, 0.25, z1), (0, 1, 0), dirt=0.0)
    yb0, yb1 = float(belt_y(z0)), float(belt_y(z1))
    parts.quad("interior", (-0.84, 0.25, z0 - 0.04), (0.84, 0.25, z0 - 0.04), (0.84, yb0, z0 - 0.04), (-0.84, yb0, z0 - 0.04), (0, 0, 1), dirt=0.0)
    parts.quad("interior", (-0.84, 0.25, z1), (0.84, 0.25, z1), (0.84, yb1, z1), (-0.84, yb1, z1), (0, 0, -1), dirt=0.0)
    zs = np.linspace(z0 - 0.05, z1, 8)
    for side in (-1, 1):
        for a, b in zip(zs[:-1], zs[1:]):
            parts.quad("interior", (side * 0.845, 0.25, a), (side * 0.845, 0.25, b),
                       (side * 0.845, float(belt_y(b)) - 0.02, b), (side * 0.845, float(belt_y(a)) - 0.02, a),
                       (-side, 0, 0), dirt=0.0)
        box(parts, "accent", (side * 0.83, 0.62, 0.1), (0.015, 0.035, 0.9))
    # painel: perfil (z, y) extrudado na largura
    prof = [(-0.74, 0.885), (-0.44, 0.915), (-0.33, 0.87), (-0.32, 0.68), (-0.55, 0.58), (-0.72, 0.56)]
    for (za, ya), (zb, yb) in zip(prof[:-1], prof[1:]):
        normal = unit((0, zb - za, -(yb - ya)))
        if normal[1] * (ya - 0.72) + normal[2] * (za + 0.55) < 0:
            normal = -normal
        parts.quad("interior", (-0.83, ya, za), (0.83, ya, za), (0.83, yb, zb), (-0.83, yb, zb), normal, dirt=0.0)
    box(parts, "trim", (DRIVER_X, 0.905, -0.40), (0.34, 0.05, 0.10), rot_x=0.12)        # viseira
    screen_quad(parts, (DRIVER_X, 0.845, -0.318), 0.27, 0.11, -0.2, (0.0, 0.0, 1.0, 256 / ATLAS_H))   # instrumentos
    screen_quad(parts, (0.02, 0.77, -0.308), 0.24, 0.12, 0.0, (0.0, 256 / ATLAS_H, 1.0, 512 / ATLAS_H))        # multimídia
    box(parts, "trim", (0.0, 0.37, 0.15), (0.26, 0.24, 1.25))                           # túnel
    box(parts, "chrome", (0.0, 0.54, 0.02), (0.035, 0.10, 0.035), rot_x=-0.25)          # alavanca
    for x in (DRIVER_X, -DRIVER_X):
        superellipsoid(parts, "seat", (x, 0.34, 0.20), (0.25, 0.075, 0.27), e=0.45)
        superellipsoid(parts, "seat", (x, 0.68, 0.50), (0.24, 0.34, 0.075), e=0.45, rot_x=0.33)
        superellipsoid(parts, "seat", (x, 1.04, 0.625), (0.12, 0.085, 0.06), e=0.55, rot_x=0.2)
        for s in (-1, 1):
            superellipsoid(parts, "accent", (x + s * 0.21, 0.66, 0.475), (0.045, 0.28, 0.085), e=0.6, rot_x=0.33)


def body(parts):
    extra = []
    for za in (-AXLE_Z, AXLE_Z):
        for f in (-1.0, -0.985, -0.9, -0.72, -0.45, -0.2, 0.0, 0.2, 0.45, 0.72, 0.9, 0.985, 1.0):
            extra.append(za + f * ARCH_R)
        extra += [za - ARCH_R - 0.014, za + ARCH_R + 0.014]
    z_list = stations(-2.20, 2.16, 0.13, extra + list(CABIN))

    def material(z, seg):
        if seg <= 2:
            return "trim"
        if seg >= 8 and CABIN[0] < z < CABIN[1]:
            return None  # abertura da cabine
        return "paint"

    pos = loft(parts, z_list, body_half, material)
    # bico e traseira arredondados + tampas
    for ring_pts, z, direction, dz in ((pos[0], -2.20, -1, 0.045), (pos[-1], 2.16, 1, 0.035)):
        center = np.array([0.0, (ring_pts[:, 1].min() + ring_pts[:, 1].max()) / 2, z])
        nose = center + (ring_pts - center) * [0.86, 0.72, 1.0]
        nose[:, 2] = z + direction * dz
        n = len(ring_pts)
        for k in range(n):
            a, b, c, d = ring_pts[k], ring_pts[(k + 1) % n], nose[(k + 1) % n], nose[k]
            if np.linalg.norm(a - b) < 1e-4:
                continue
            out = (a + b) / 2 - center
            normal = unit((out[0], out[1], direction * 0.12))
            parts.quad("paint", a, b, c, d, normal)
        end_cap(parts, nose, z + direction * dz, direction, "paint")

    # soleira entre a lateral e os vidros
    zs = stations(-0.78, 1.45, 0.14, CABIN)
    for a, b in zip(zs[:-1], zs[1:]):
        for side in (-1, 1):
            def edge(z):
                return ((side * 0.935 * float(width(z)), float(belt_y(z)), z),
                        (side * (float(glass_w(z)) - 0.004), float(belt_y(z)) - 0.010, z))
            o0, i0 = edge(a)
            o1, i1 = edge(b)
            parts.quad("paint", o0, o1, i1, i0, (0, 1, 0))

    def glass_material(z, seg):
        if seg <= 1:  # lateral
            if 0.20 < z < 0.29:
                return "trim"
            return "glass" if -0.55 < z < 0.78 else "paint"
        if seg == 2:
            return "paint"
        if z < -0.14:
            return "glass"
        return "glass" if 0.62 < z < 1.30 else "paint"

    loft(parts, stations(-0.78, 1.45, 0.11, [-0.55, -0.14, 0.20, 0.29, 0.62, 0.78, 1.30]),
         glass_half, glass_material, closed=False, lining="interior")


def details(parts):
    front, rear = -2.245, 2.195
    for s in (-1, 1):
        # faróis afilados e entradas de ar
        parts.quad("headlight", (s * 0.30, 0.425, front - 0.004), (s * 0.60, 0.450, front - 0.004),
                   (s * 0.62, 0.505, front - 0.004), (s * 0.33, 0.475, front - 0.004), (0, 0, -1), dirt=0.2)
        parts.quad("trim", (s * 0.44, 0.24, front - 0.003), (s * 0.60, 0.27, front - 0.003),
                   (s * 0.60, 0.37, front - 0.003), (s * 0.47, 0.37, front - 0.003), (0, 0, -1))
        # lanternas
        parts.quad("taillight", (s * 0.34, 0.690, rear + 0.004), (s * 0.69, 0.700, rear + 0.004),
                   (s * 0.66, 0.790, rear + 0.004), (s * 0.36, 0.765, rear + 0.004), (0, 0, 1), dirt=0.25)
        parts.quad("reverse", (s * 0.22, 0.715, rear + 0.004), (s * 0.31, 0.715, rear + 0.004),
                   (s * 0.31, 0.750, rear + 0.004), (s * 0.22, 0.750, rear + 0.004), (0, 0, 1), dirt=0.25)
        # escapamentos
        for r, x, mat in ((0.062, 0.0, "chrome"), (0.045, 0.006, "trim")):
            for k in range(12):
                a, b = k * np.pi / 6, (k + 1) * np.pi / 6
                p = lambda t, z, rr=r: (s * 0.46 + np.cos(t) * rr, 0.315 + np.sin(t) * rr, z)
                if mat == "chrome":
                    parts.quad(mat, p(a, 2.08), p(b, 2.08), p(b, 2.235), p(a, 2.235),
                               (np.cos((a + b) / 2), np.sin((a + b) / 2), 0), dirt=0.6)
                parts.add(mat, [p(a, 2.20 + x), p(b, 2.20 + x), (s * 0.46, 0.315, 2.20 + x)],
                          [0, 1, 2], nrm=[(0, 0, 1)] * 3, dirt=0.6)
        # retrovisores
        superellipsoid(parts, "paint", (s * 1.005, 0.975, -0.56), (0.115, 0.062, 0.068), e=0.6)
        # espelho chanfrado, com a normal inclinada para cima: reflete o céu, como um retrovisor real
        mx, my, mw, mh, cut = s * 1.006, 0.978, 0.082, 0.040, 0.022
        ring = [(-mw + cut, -mh), (mw - cut, -mh), (mw, -mh + cut), (mw, mh - cut),
                (mw - cut, mh), (-mw + cut, mh), (-mw, mh - cut), (-mw, -mh + cut)]
        face = [(mx + x, my + y, -0.489) for x, y in ring]
        fan = [v for i in range(1, 7) for v in (0, i, i + 1)]
        parts.add("mirror", face, fan, nrm=[unit((0, 0.16, 1))] * 8, dirt=0.0)
        box(parts, "trim", (s * 0.89, 0.93, -0.56), (0.13, 0.025, 0.06))
        box(parts, "trim", (s * 0.45, 1.035, 1.97), (0.035, 0.16, 0.09), rot_x=-0.25)    # suportes da asa
        box(parts, "accent", (s * 0.755, 1.11, 2.02), (0.022, 0.12, 0.24))
    box(parts, "trim", (0, 1.115, 2.02), (1.50, 0.022, 0.20), rot_x=0.10)                # asa
    parts.quad("trim", (-0.36, 0.215, front - 0.002), (0.36, 0.215, front - 0.002),
               (0.33, 0.385, front - 0.002), (-0.33, 0.385, front - 0.002), (0, 0, -1))  # grade
    for y in (0.27, 0.325):
        box(parts, "chrome", (0, y, front - 0.008), (0.62, 0.010, 0.006), dirt=0.6)
    box(parts, "trim", (0, 0.168, -2.10), (1.62, 0.028, 0.34), dirt=1.0)                 # splitter
    box(parts, "trim", (0, 0.355, 2.14), (1.30, 0.17, 0.12), dirt=1.0)                   # difusor
    for x in (-0.3, -0.1, 0.1, 0.3):
        box(parts, "trim", (x, 0.30, 2.17), (0.014, 0.14, 0.16), dirt=1.0)
    box(parts, "trim", (0, 0.745, rear - 0.004), (0.66, 0.012, 0.01))
    box(parts, "taillight", (0, 0.768, rear + 0.001), (0.70, 0.014, 0.008), dirt=0.2)    # filete
    for z, d in ((front - 0.012, -1), (rear + 0.012, 1)):
        y = 0.355 if d < 0 else 0.56
        s = d  # mantém o texto legível dos dois lados
        v0 = 512 / ATLAS_H
        parts.quad("plate", (-0.20 * s, y - 0.056, z), (0.20 * s, y - 0.056, z), (0.20 * s, y + 0.056, z),
                   (-0.20 * s, y + 0.056, z), (0, 0, d), uv=((0, 1), (1, 1), (1, v0), (0, v0)), dirt=0.3)


def steering_wheel(parts):
    """Volante no plano XY local, eixo +Z apontando para o motorista."""
    major, minor, n, m = 0.172, 0.022, 36, 8
    pos, nrm, idx = [], [], []
    for i in range(n + 1):
        a = 2 * np.pi * i / n
        flat = max(np.sin(a), -0.80)          # base achatada
        c = np.array([np.cos(a) * major, flat * major, 0.0])
        out = unit((np.cos(a), np.sin(a), 0))
        for j in range(m + 1):
            t = 2 * np.pi * j / m
            nv = out * np.cos(t) + np.array([0, 0, 1.0]) * np.sin(t)
            pos.append(c + nv * minor)
            nrm.append(nv)
    for i in range(n):
        for j in range(m):
            a = i * (m + 1) + j
            idx.extend([a, a + m + 1, a + 1, a + 1, a + m + 1, a + m + 2])
    parts.add("leather", pos, idx, nrm=nrm, dirt=0.0)
    box(parts, "leather", (0, 0.0, -0.012), (0.33, 0.038, 0.018))
    box(parts, "leather", (0, -0.075, -0.012), (0.036, 0.13, 0.018))
    superellipsoid(parts, "trim", (0, 0, -0.005), (0.062, 0.048, 0.022), e=0.5)
    box(parts, "accent", (0, major, 0.020), (0.026, 0.030, 0.012))


def wheel(parts):
    lathe(parts, "tire", [(-0.118, 0.235), (-0.140, 0.285), (-0.136, 0.320), (-0.112, 0.338), (-0.075, 0.342),
                          (-0.045, 0.342)], dirt=1.0)
    lathe(parts, "tread", [(-0.045, 0.342), (-0.030, 0.330), (-0.018, 0.342)], dirt=1.0)
    lathe(parts, "tire", [(-0.018, 0.342), (0.018, 0.342)], dirt=1.0)
    lathe(parts, "tread", [(0.018, 0.342), (0.030, 0.330), (0.045, 0.342)], dirt=1.0)
    lathe(parts, "tire", [(0.045, 0.342), (0.075, 0.342), (0.112, 0.338), (0.136, 0.320), (0.140, 0.285),
                          (0.118, 0.235)], dirt=1.0)
    lathe(parts, "lip", [(0.118, 0.236), (0.130, 0.232), (0.126, 0.218), (0.104, 0.212)], dirt=0.7)
    lathe(parts, "rim", [(0.104, 0.212), (-0.115, 0.205)], outward=False, dirt=0.7)
    lathe(parts, "rim", [(0.118, 0.001), (0.116, 0.040), (0.092, 0.066), (0.060, 0.072)], dirt=0.7)
    lathe(parts, "disc", [(0.005, 0.060), (0.005, 0.172)], dirt=0.3)
    lathe(parts, "lip", [(0.121, 0.001), (0.119, 0.022)], dirt=0.5)
    for k in range(5):
        for off in (-0.13, 0.13):
            a = 2 * np.pi * k / 5 + off
            spread = off * 0.55
            d = np.array([0, np.cos(a + spread * 0.5), np.sin(a + spread * 0.5)])
            center = d * 0.138 + [0.090, 0, 0]
            box(parts, "rim", center, (0.028, 0.160, 0.026), rot_x=a + spread * 0.5, dirt=0.7)


def caliper(parts):
    for k in range(6):
        a0, a1 = np.radians(35 + k * 13), np.radians(35 + (k + 1) * 13)

        def p(x, r, a):
            return (x, r * np.sin(a), r * np.cos(a))

        parts.quad("caliper", p(0.045, 0.115, a0), p(0.045, 0.115, a1), p(0.045, 0.188, a1), p(0.045, 0.188, a0), (1, 0, 0), dirt=0.5)
        am = (a0 + a1) / 2
        parts.quad("caliper", p(-0.01, 0.188, a0), p(0.045, 0.188, a0), p(0.045, 0.188, a1), p(-0.01, 0.188, a1), (0, np.sin(am), np.cos(am)), dirt=0.5)


ATLAS_H = 656  # 0-256 painel, 256-512 multimídia, 512-656 placa


def atlas_texture():
    """Painel de instrumentos, tela multimídia e placa numa só textura."""
    img = Image.new("RGB", (512, ATLAS_H), (4, 10, 14))
    d = ImageDraw.Draw(img)

    def font(size, weight):
        f = ImageFont.truetype(str(ROOT / "assets" / "fonts" / "Montserrat.ttf"), size)
        f.set_variation_by_name(weight)
        return f

    for cx, label, hot in ((128, "km/h", False), (384, "x1000", True)):
        d.arc((cx - 104, 30, cx + 104, 238), 135, 405, fill=(40, 190, 200), width=8)
        if hot:
            d.arc((cx - 104, 30, cx + 104, 238), 340, 405, fill=(235, 80, 55), width=10)
        for k in range(10):
            a = np.radians(135 + k * 30)
            d.line((cx + np.cos(a) * 80, 134 + np.sin(a) * 80, cx + np.cos(a) * 96, 134 + np.sin(a) * 96),
                   fill=(220, 230, 230), width=4)
        d.line((cx, 134, cx - 62, 186), fill=(245, 90, 60), width=7)
        d.text((cx, 196), label, font=font(24, "Bold"), fill=(180, 200, 200), anchor="mm")
    d.text((256, 340), "MARÉ ALTA", font=font(46, "ExtraBold"), fill=(240, 236, 224), anchor="mm")
    d.text((256, 396), "CIRCUITO DA COSTA  2,5 km", font=font(24, "Bold"), fill=(90, 200, 205), anchor="mm")
    for k in range(5):
        d.line((60, 440 + k * 6, 452, 440 + k * 6 - 30), fill=(235, 90, 60) if k < 2 else (40, 190, 200), width=3)
    # placa
    d.rectangle((0, 512, 511, 655), fill=(236, 232, 222))
    d.rectangle((0, 512, 511, 544), fill=(12, 92, 104))
    d.text((256, 528), "FESTIVAL MARÉ ALTA", font=font(22, "Bold"), fill=(240, 240, 235), anchor="mm")
    d.text((256, 600), "MARÉ 07", font=font(84, "ExtraBold"), fill=(24, 28, 34), anchor="mm")
    d.rectangle((0, 512, 511, 655), outline=(40, 40, 40), width=6)
    img.save(ROOT / "assets" / "textures" / "car_decals.png", optimize=True)


MATERIALS = {
    "shell": dict(color=(0.2, 0.22, 0.25, 1), metallic=0.4, roughness=0.4),
    "lights": dict(color=(0.6, 0.2, 0.2, 1), roughness=0.1),
    "decal": dict(color=(1, 1, 1, 1), roughness=0.3),
    "glass": dict(color=(0.02, 0.04, 0.05, 0.66), metallic=0.7, roughness=0.04, blend=True, double_sided=True),
}


def main():
    atlas_texture()
    g = GLB()
    ids = {name: g.material(name, **spec) for name, spec in MATERIALS.items()}
    total = 0
    q_tilt = [np.sin(-STEER_TILT / 2), 0, 0, np.cos(STEER_TILT / 2)]
    at_wheel = (TRACK_X, WHEEL_R, -AXLE_Z)
    for node, builders, translation, rotation, groups in (
            ("Body", (body, interior, details), None, None, ("shell",)),
            ("Details", (body, interior, details), None, None, ("lights", "decal", "glass")),
            ("SteeringWheel", (steering_wheel,), STEER_POS, q_tilt, ("shell",)),
            ("Wheel", (wheel,), at_wheel, None, ("shell",)),
            ("Caliper", (caliper,), at_wheel, None, ("shell",))):
        parts = Parts()
        for fn in builders:
            fn(parts)
        prims = [parts.b[name].primitive(ids[name], with_tangents=False) for name in groups if name in parts.b]
        tris = sum(len(p["idx"]) // 3 for p in prims)
        total += tris * (4 if node in ("Wheel", "Caliper") else 1)
        g.node(node, g.mesh(node, prims), translation=translation, rotation=rotation)
        print(f"  {node}: {tris} triângulos, {len(prims)} superfícies")
    g.save(ROOT / "assets" / "models" / "car.glb")
    print(f"carro completo: {total} triângulos")


if __name__ == "__main__":
    main()
