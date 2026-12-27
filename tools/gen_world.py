"""Malhas do mundo: pista, acostamento, zebras, terreno, guard-rail, objetos e posições.

Saídas: assets/models/{road,terrain,barriers,props}.glb e assets/data/placements.json
    python3 tools/gen_world.py
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import trimesh
from scipy.spatial import Delaunay, cKDTree

import noise as nz
from glb import GLB, MeshBuilder, grid_indices, vertex_normals

ROOT = Path(__file__).resolve().parents[1]
TRACK = json.loads((ROOT / "assets" / "data" / "track.json").read_text())
N = TRACK["count"]
STEP = TRACK["spacing"]
LEN = TRACK["length"]
SC = TRACK["scale"]
C = np.stack([TRACK["x"], TRACK["y"], TRACK["z"]], 1)
T = np.stack([TRACK["tx"], TRACK["ty"], TRACK["tz"]], 1)
R = np.cross(T, [0.0, 1.0, 0.0])
R /= np.linalg.norm(R, axis=1, keepdims=True)
HW = np.array(TRACK["half_width"])
BANK = np.array(TRACK["bank"])
CURV = np.array(TRACK["curvature"])
DIRT = np.array(TRACK["dirt"])
SHOULDER = 1.5
TREE = cKDTree(C[:, [0, 2]])
RNG = np.random.default_rng(2026)
UP = np.array([0.0, 1.0, 0.0])


def ss(t):
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


def road_point(i, lat, lift=0.0):
    """Ponto sobre a pista na amostra i, deslocado `lat` metros para a direita."""
    i = i % N
    hw = HW[i]
    crown = 0.035 * max(0.0, 1.0 - (min(abs(lat), hw) / hw) ** 2)
    edge_lat = np.clip(lat, -hw - SHOULDER, hw + SHOULDER)
    p = C[i] + R[i] * lat
    p[1] += crown - edge_lat * np.tan(BANK[i]) + lift
    return p


# ------------------------------------------------------------------ litoral e relevo
def coast_z(x):
    return SC * (216 + 14 * np.sin(x * 0.011) + 10 * np.sin(x * 0.029 + 1.3))


def coast_x(z):
    return SC * (-484 + 12 * np.sin(z * 0.02) + 7 * np.sin(z * 0.047))


def inland(x, z):
    return np.minimum(coast_z(x) - z, x - coast_x(z))


def fbm_world(x, z, scale, seed):
    return nz.fbm((x / scale / 16.0) % 1.0, (z / scale / 16.0) % 1.0, 16, 4, seed)


def natural_height(x, z):
    h = 4.2 + 17.0 * ss((170 * SC - z) / (370 * SC))
    h += (fbm_world(x, z, 190, 5) - 0.5) * 16 + (fbm_world(x, z, 48, 6) - 0.5) * 4
    h += 17 * np.exp(-(((x + 330 * SC) ** 2 + (z + 20) ** 2) / 120 ** 2))
    h += 14 * np.exp(-(((x - 120) ** 2 + (z + 40) ** 2) / 150 ** 2))
    h += 85 * ss((-300 * SC - z) / 320) * (0.25 + fbm_world(x, z, 260, 7))
    h += 45 * ss((x - 505 * SC) / 260) * (0.3 + fbm_world(x, z, 220, 8))
    t = ss((inland(x, z) + 6) / 24)
    return -7.0 + (np.maximum(h, 1.4) + 7.0) * t


def shaped_height(x, z):
    """Relevo final: acompanha a pista perto dela e volta ao natural ao longe."""
    d, i = TREE.query(np.stack([x, z], -1))
    edge = HW[i] + SHOULDER
    near = C[i, 1] - 0.35
    t = ss((d - edge - 1.0) / 24.0)
    return near + (natural_height(x, z) - near) * t, d, i


def build_terrain():
    pts, ys = [], []
    for i in range(N):                                   # bordas exatas do acostamento
        for side in (-1, 1):
            lat = side * (HW[i] + SHOULDER - 0.04)
            p = road_point(i, lat, -0.11)
            pts.append((p[0], p[2])); ys.append(p[1])
    for off, step in zip((1.6, 4.8, 10.0, 17.0, 26.0), (2, 2, 3, 4, 5)):
        for i in range(0, N, step):
            for side in (-1, 1):
                p = C[i] + R[i] * side * (HW[i] + SHOULDER + off)
                d, j = TREE.query([p[0], p[2]])
                if d < HW[j] + SHOULDER + off - 0.7:
                    continue
                h, _, _ = shaped_height(np.array(p[0]), np.array(p[2]))
                pts.append((p[0], p[2])); ys.append(float(h))

    def grid(xmin, xmax, zmin, zmax, step, keep):
        gx, gz = np.meshgrid(np.arange(xmin, xmax, step), np.arange(zmin, zmax, step))
        g = np.stack([gx.ravel(), gz.ravel()], 1) + RNG.uniform(-step * .22, step * .22, (gx.size, 2))
        g = g[keep(g)]
        h, _, _ = shaped_height(g[:, 0], g[:, 1])
        pts.extend(map(tuple, g)); ys.extend(h.tolist())

    lo = C[:, [0, 2]].min(0) - 90
    hi = C[:, [0, 2]].max(0) + 90
    grid(lo[0], hi[0], lo[1], hi[1], 13.0, lambda g: TREE.query(g)[0] > 36)
    grid(-1000, 900, -820, 420, 40.0, lambda g: ~((g[:, 0] > lo[0] - 20) & (g[:, 0] < hi[0] + 20)
                                                  & (g[:, 1] > lo[1] - 20) & (g[:, 1] < hi[1] + 20)))
    pts = np.array(pts); ys = np.array(ys)
    tri = Delaunay(pts)
    f = tri.simplices.copy()
    centroid = pts[f].mean(1)
    d, i = TREE.query(centroid)
    keep = (d > HW[i] + SHOULDER - 0.1) & (ys[f].max(1) > -5.5)
    longest = np.max([np.linalg.norm(pts[f[:, a]] - pts[f[:, b]], axis=1) for a, b in ((0, 1), (1, 2), (2, 0))], axis=0)
    keep &= longest < 95
    f = f[keep]
    a, b, c = pts[f[:, 0]], pts[f[:, 1]], pts[f[:, 2]]
    ny = (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0]) - (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1])
    f[ny < 0] = f[ny < 0][:, [0, 2, 1]]
    pos = np.stack([pts[:, 0], ys, pts[:, 1]], 1).astype(np.float32)
    nrm = vertex_normals(pos, f.ravel())

    d, i = TREE.query(pts)
    edge = HW[i] + SHOULDER
    rock = ss((0.90 - nrm[:, 1]) / 0.14)
    sandw = ss((3.0 - ys) / 1.8) * (1 - rock)
    dirtw = ss((edge + 3.2 - d) / 2.6) * 0.8
    dirtw = np.maximum(dirtw, ss((edge + 9 - d) / 6) * DIRT[i] * 0.95) * (1 - rock)
    sandw *= 1 - dirtw
    grass = np.clip(1 - rock - sandw - dirtw, 0, 1)
    col = np.stack([grass, rock, sandw, dirtw], 1)
    col /= col.sum(1, keepdims=True)

    g = GLB()
    mat = g.material("terrain", (0.3, 0.35, 0.18, 1), roughness=0.95)
    cen = pos[f].mean(1)
    tile = (np.floor((cen[:, 0] + 1000) / 240).astype(int), np.floor((cen[:, 2] + 820) / 240).astype(int))
    keys = sorted(set(zip(tile[0].tolist(), tile[1].tolist())))
    for tx, tz in keys:
        sel = f[(tile[0] == tx) & (tile[1] == tz)]
        used, inv = np.unique(sel.ravel(), return_inverse=True)
        prim = {"pos": pos[used], "idx": inv, "nrm": nrm[used], "col": col[used],
                "uv": pos[used][:, [0, 2]] / 8.0, "material": mat}
        name = f"Terrain_{tx:02d}_{tz:02d}-col"
        g.node(name, g.mesh(name, [prim]))
    g.save(ROOT / "assets" / "models" / "terrain.glb")
    print(f"terreno: {len(f)} triângulos, {len(keys)} blocos")

    lookup = Delaunay(pts)
    valid = np.zeros(len(lookup.simplices), bool)
    kept = {tuple(sorted(s)) for s in f.tolist()}
    for k, s in enumerate(lookup.simplices.tolist()):
        valid[k] = tuple(sorted(s)) in kept

    def mesh_height(x, z):
        k = int(lookup.find_simplex([x, z]))
        if k < 0 or not valid[k]:
            return None
        s = lookup.simplices[k]
        t = lookup.transform[k]
        bary = t[:2] @ (np.array([x, z]) - t[2])
        w = np.array([bary[0], bary[1], 1 - bary.sum()])
        return float(w @ ys[s])

    return mesh_height


# ------------------------------------------------------------------------- pista
def build_road():
    g = GLB()
    m_asphalt = g.material("asphalt", (0.05, 0.05, 0.055, 1), roughness=0.5)
    m_dirt = g.material("dirt", (0.35, 0.24, 0.14, 1), roughness=0.95)
    m_curb = g.material("curb", (1, 1, 1, 1), roughness=0.55)
    chunks = 12
    total = 0
    for k in range(chunks):
        i0, i1 = round(k * N / chunks), round((k + 1) * N / chunks)
        asphalt, dirt, curb = MeshBuilder(), MeshBuilder(), MeshBuilder()

        def strip(builder, i, lats_a, lats_b, lift=0.0, shoulder=0.0):
            rows_pos, rows_uv, rows_uv2, rows_col = [], [], [], []
            for j, lats in ((i, lats_a), (i + 1, lats_b)):
                s = j * STEP
                for lat in lats:
                    rows_pos.append(road_point(j, lat, lift))
                    rows_uv.append((lat / 5.0, s / 5.0))
                    rows_uv2.append((lat / HW[j % N], s))
                    rows_col.append((DIRT[j % N], shoulder, 0.0, 1.0))
            builder.add(rows_pos, grid_indices(2, len(lats_a), flip=True), rows_uv, rows_uv2, rows_col)

        for i in range(i0, i1):
            a, b = i % N, (i + 1) % N

            def lats(j):
                hw = HW[j]
                e = 1 - 0.32 / hw
                return [-hw, -e * hw, -0.62 * hw, -0.31 * hw, 0.0, 0.31 * hw, 0.62 * hw, e * hw, hw]
            pure_dirt = DIRT[a] > 0.995 and DIRT[b] > 0.995
            strip(dirt if pure_dirt else asphalt, i, lats(a), lats(b))
            for side in (-1, 1):
                la = [side * HW[a], side * (HW[a] + 0.7), side * (HW[a] + SHOULDER)]
                lb = [side * HW[b], side * (HW[b] + 0.7), side * (HW[b] + SHOULDER)]
                if side < 0:
                    la, lb = la[::-1], lb[::-1]
                strip(dirt, i, la, lb, lift=-0.025, shoulder=1.0)
            if abs(CURV[a]) > 1 / 62 and DIRT[a] < 0.5:      # zebra no lado de dentro
                side = 1 if CURV[a] > 0 else -1
                stripe = (0.62, 0.05, 0.04, 1) if (i // 1) % 2 == 0 else (0.82, 0.80, 0.76, 1)
                pos, uv = [], []
                for j in (i, i + 1):
                    hw = HW[j % N]
                    row = [(hw - 0.2, 0.012), (hw + 0.3, 0.055), (hw + 0.95, 0.008)]
                    if side < 0:
                        row = [(-l, h) for l, h in row][::-1]
                    else:
                        pass
                    for lat, h in row:
                        pos.append(road_point(j, lat, h))
                        uv.append((lat, j * STEP))
                curb.add(pos, grid_indices(2, 3, flip=True), uv, col=[stripe] * 6)
        prims = []
        for builder, mat in ((asphalt, m_asphalt), (dirt, m_dirt), (curb, m_curb)):
            if builder.count:
                prim = builder.primitive(mat, with_tangents=mat != m_curb)
                total += len(prim["idx"]) // 3
                prims.append(prim)
        name = f"Road_{k:02d}-col"
        g.node(name, g.mesh(name, prims))
    g.save(ROOT / "assets" / "models" / "road.glb")
    print(f"pista: {total} triângulos, {chunks} trechos")


# ------------------------------------------------------------------- guard-rail
def box(center, size, yaw=0.0):
    hx, hy, hz = (s / 2 for s in size)
    faces = [
        ((1, 0, 0), [(hx, -hy, hz), (hx, -hy, -hz), (hx, hy, -hz), (hx, hy, hz)]),
        ((-1, 0, 0), [(-hx, -hy, -hz), (-hx, -hy, hz), (-hx, hy, hz), (-hx, hy, -hz)]),
        ((0, 1, 0), [(-hx, hy, hz), (hx, hy, hz), (hx, hy, -hz), (-hx, hy, -hz)]),
        ((0, -1, 0), [(-hx, -hy, -hz), (hx, -hy, -hz), (hx, -hy, hz), (-hx, -hy, hz)]),
        ((0, 0, 1), [(-hx, -hy, hz), (hx, -hy, hz), (hx, hy, hz), (-hx, hy, hz)]),
        ((0, 0, -1), [(hx, -hy, -hz), (-hx, -hy, -hz), (-hx, hy, -hz), (hx, hy, -hz)]),
    ]
    c, s = np.cos(yaw), np.sin(yaw)
    rot = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
    pos, idx, uv, nrm = [], [], [], []
    for k, (n, quad) in enumerate(faces):
        pos.extend(np.array(quad) @ rot.T + center)
        nrm.extend([rot @ np.array(n)] * 4)
        uv.extend([(0, 1), (1, 1), (1, 0), (0, 0)])
        idx.extend([k * 4 + j for j in (0, 1, 2, 0, 2, 3)])
    return np.array(pos), np.array(idx), np.array(uv), np.array(nrm)


def add_box(builder, center, size, yaw=0.0, col=None):
    pos, idx, uv, nrm = box(np.asarray(center, float), size, yaw)
    builder.add(pos, idx, uv, nrm=nrm, col=None if col is None else [col] * len(pos))


def runs(flags):
    """Intervalos [a, b) contínuos verdadeiros numa lista circular."""
    n = len(flags)
    if all(flags):
        return [(0, n)]
    start = next(i for i in range(n) if not flags[i])
    out, a = [], None
    for k in range(start, start + n + 1):
        f = flags[k % n] if k < start + n else False
        if f and a is None:
            a = k
        elif not f and a is not None:
            out.append((a, k))
            a = None
    return out


def build_barriers():
    g = GLB()
    m_rail = g.material("rail", (0.62, 0.64, 0.66, 1), metallic=0.9, roughness=0.4, double_sided=True)
    m_wall = g.material("wall", (1, 0, 1, 1))
    chunks = 12
    visual = [MeshBuilder() for _ in range(chunks)]
    wall = [MeshBuilder() for _ in range(chunks)]
    profile = [(0.07, 0.40), (-0.015, 0.48), (0.055, 0.565), (-0.015, 0.65), (0.07, 0.73)]
    for side, key in ((-1, "rail_left"), (1, "rail_right")):
        for a, b in runs(TRACK[key]):
            for i in range(a, b - 1):
                chunk = (i % N) * chunks // N
                drop = [min(1.0, (j - a) / 3.0, (b - 1 - j) / 3.0) for j in (i, i + 1)]
                pos, uv = [], []
                for j, dp in zip((i, i + 1), drop):
                    for o, h in profile:
                        lat = side * (HW[j % N] + 1.22 + o)
                        pos.append(road_point(j, lat, -0.04 + h * (0.25 + 0.75 * max(dp, 0))))
                        uv.append((j * STEP / 2.0, h * 2.0))
                visual[chunk].add(pos, grid_indices(2, len(profile), flip=side > 0), uv)
                if i % 2 == 0:
                    k_h = 0.25 + 0.75 * max(min(drop), 0.0)  # pontas rebaixadas
                    p = road_point(i, side * (HW[i % N] + 1.36), 0.34 * k_h)
                    yaw = np.arctan2(T[i % N, 0], T[i % N, 2])
                    add_box(visual[chunk], p, (0.07, 0.76 * k_h, 0.09), yaw)
                q = []
                for j in (i, i + 1):
                    p = road_point(j, side * (HW[j % N] + 1.24))
                    q.extend([p + [0, -0.6, 0], p + [0, 1.15, 0]])
                wall[chunk].add(q, [0, 1, 2, 2, 1, 3, 0, 2, 1, 2, 3, 1])
    tris = 0
    for k in range(chunks):
        if visual[k].count:
            prim = visual[k].primitive(m_rail, with_tangents=True)
            tris += len(prim["idx"]) // 3
            g.node(f"Rail_{k:02d}", g.mesh(f"Rail_{k:02d}", [prim]))
        if wall[k].count:
            g.node(f"RailWall_{k:02d}-colonly", g.mesh(f"RailWall_{k:02d}", [wall[k].primitive(m_wall)]))
    g.save(ROOT / "assets" / "models" / "barriers.glb")
    print(f"guard-rail: {tris} triângulos")


# ------------------------------------------------------------------------ objetos
def tube(builder, path, radii, sides=8, v_scale=1.0, u_rep=1.0):
    path = np.asarray(path, float)
    rows = []
    lengths = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))])
    uv = []
    for i, (p, r) in enumerate(zip(path, radii)):
        d = path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]
        d /= np.linalg.norm(d)
        a = np.cross(d, [0, 0, 1] if abs(d[2]) < 0.9 else [1, 0, 0])
        a /= np.linalg.norm(a)
        b = np.cross(d, a)
        for k in range(sides + 1):
            t = 2 * np.pi * k / sides
            rows.append(p + (a * np.cos(t) + b * np.sin(t)) * r)
            uv.append((u_rep * k / sides, lengths[i] * v_scale))
    idx = grid_indices(len(path), sides + 1)
    rows = np.array(rows)
    # garante a face para fora
    tri = idx.reshape(-1, 3)
    mid = rows[tri[0]].mean(0)
    n = np.cross(rows[tri[0, 1]] - rows[tri[0, 0]], rows[tri[0, 2]] - rows[tri[0, 0]])
    if np.dot(n, mid - path[0]) < 0:
        idx = tri[:, [0, 2, 1]].ravel()
    builder.add(rows, idx, uv)


def card(builder, center, right, up, normal=None, uv=((0, 1), (1, 1), (1, 0), (0, 0)), col=None):
    c, r, u = (np.asarray(v, float) for v in (center, right, up))
    pos = [c - r / 2 - u / 2, c + r / 2 - u / 2, c + r / 2 + u / 2, c - r / 2 + u / 2]
    nrm = None
    if normal is not None:
        n = np.asarray(normal, float)
        nrm = [n / np.linalg.norm(n)] * 4
    builder.add(pos, [0, 1, 2, 0, 2, 3], uv, nrm=nrm, col=None if col is None else [col] * 4)


def blob(builder, center, scale, subdivisions=1, noise=0.0, seed=0):
    s = trimesh.creation.icosphere(subdivisions=subdivisions, radius=1.0)
    v = np.array(s.vertices)
    if noise:
        r = np.random.default_rng(seed)
        dirs = r.normal(size=(6, 3))
        amp = 1 + noise * np.mean([np.sin(v @ d * 2.3 + r.uniform(0, 6)) for d in dirs], axis=0) * 2
        v = v * amp[:, None]
    v = v * scale + center
    builder.add(v, np.array(s.faces).ravel(), v[:, [0, 2]] * 0.45 + v[:, 1:2] * 0.3)


def prop(g, name, parts):
    prims = [builder.primitive(mat, with_tangents=True) for builder, mat in parts if builder.count]
    g.node(name, g.mesh(name, prims))
    return sum(len(p["idx"]) // 3 for p in prims)


def build_props():
    g = GLB()
    M = lambda name, color, **kw: g.material(name, color, **kw)
    bark = M("bark", (0.35, 0.26, 0.18, 1))
    pine_bark = M("pine_bark", (0.24, 0.15, 0.10, 1))
    palm_leaf = M("palm_leaf", (0.3, 0.45, 0.15, 1), mask=True, double_sided=True)
    coconut = M("coconut", (0.24, 0.14, 0.05, 1), roughness=0.6)
    bush = M("bush_leaf", (0.22, 0.36, 0.13, 1), mask=True, double_sided=True)
    pine = M("pine_leaf", (0.14, 0.26, 0.14, 1), mask=True, double_sided=True)
    grass = M("grass_blade", (0.42, 0.45, 0.2, 1), mask=True, double_sided=True)
    rock = M("rock", (0.4, 0.33, 0.27, 1), roughness=0.9)
    pole = M("pole", (0.1, 0.11, 0.13, 1), metallic=0.8, roughness=0.45)
    glow = M("lamp_glow", (1.0, 0.85, 0.6, 1), emissive=(1.0, 0.75, 0.4))
    flag = M("flag", (1, 1, 1, 1), double_sided=True)
    banner = M("banner", (1, 1, 1, 1), roughness=0.7)
    screen = M("screen", (0.02, 0.02, 0.03, 1), roughness=0.3)
    truss = M("truss", (0.55, 0.57, 0.6, 1), metallic=0.9, roughness=0.35)
    white = M("tent_white", (0.86, 0.84, 0.8, 1), double_sided=True)
    coral = M("tent_coral", (0.75, 0.16, 0.12, 1), double_sided=True)
    teal = M("tent_teal", (0.04, 0.30, 0.33, 1), double_sided=True)
    concrete = M("concrete", (0.55, 0.53, 0.5, 1), roughness=0.85)
    ad = M("barrier_ad", (1, 1, 1, 1), roughness=0.5)
    chevron = M("chevron", (1, 1, 1, 1), roughness=0.5)
    island = M("island", (0.09, 0.11, 0.16, 1), roughness=1.0)
    stats = {}

    # palmeira
    trunk, leaves, nuts = MeshBuilder(), MeshBuilder(), MeshBuilder()
    t = np.linspace(0, 1, 14)
    path = np.stack([1.35 * t ** 2, 7.0 * t, 0.15 * np.sin(t * 3)], 1)
    radii = (0.25 - 0.11 * t) * (1 + 0.10 * np.abs(np.sin(t * 40))) * (1 + 0.5 * np.exp(-t * 14))
    tube(trunk, path, radii, sides=9, v_scale=0.55, u_rep=2)
    top = path[-1] + [0, 0.1, 0]
    for k in range(13):
        yaw = k * 2.399 + RNG.uniform(-0.2, 0.2)
        lift = RNG.uniform(0.05, 0.9) if k < 9 else RNG.uniform(0.9, 1.25)
        length = RNG.uniform(3.0, 3.8)
        d = np.array([np.cos(yaw), 0, np.sin(yaw)])
        side = np.array([-d[2], 0, d[0]])
        rows, uvs, nrms = [], [], []
        for j, u in enumerate(np.linspace(0, 1, 8)):
            q = top + d * length * u * np.cos(lift * 0.6) + UP * length * (u * np.sin(lift) - 0.72 * u * u)
            w = 1.35 * np.sin(np.pi * (0.10 + 0.84 * u)) ** 0.7
            for lat, uu in ((-0.5, 0.0), (0.0, 0.5), (0.5, 1.0)):
                rows.append(q + side * w * lat - UP * abs(lat) * w * 0.45)
                uvs.append((uu, 1 - u))
                n = UP + side * lat * 0.9 + d * u * 0.7
                nrms.append(n / np.linalg.norm(n))
        leaves.add(rows, grid_indices(8, 3), uvs, nrm=nrms)
    for k in range(4):
        a = k * np.pi / 2 + 0.4
        blob(nuts, top + [np.cos(a) * 0.2, -0.22, np.sin(a) * 0.2], (0.14, 0.17, 0.14))
    stats["Palm"] = prop(g, "Palm", [(trunk, bark), (leaves, palm_leaf), (nuts, coconut)])

    # arbusto
    b = MeshBuilder()
    for k in range(8):
        a = k * 2.399
        c = np.array([np.cos(a) * 0.38, 0.52 + 0.22 * RNG.uniform(-1, 1), np.sin(a) * 0.38])
        yaw = a + RNG.uniform(-0.6, 0.6)
        right = np.array([np.sin(yaw), 0, -np.cos(yaw)]) * 1.35
        up = np.array([np.cos(yaw) * 0.35, 1.0, np.sin(yaw) * 0.35]) * 1.05
        card(b, c, right, up, normal=c - [0, 0.1, 0] + [0, 0.5, 0])
    stats["Bush"] = prop(g, "Bush", [(b, bush)])

    # tufo de capim
    b = MeshBuilder()
    for k in range(3):
        yaw = k * np.pi / 3 + 0.2
        card(b, (0, 0.27, 0), (np.cos(yaw) * 0.95, 0, np.sin(yaw) * 0.95), (0, 0.58, 0), normal=(0, 1, 0))
    stats["Grass"] = prop(g, "Grass", [(b, grass)])

    # pinheiro-manso
    trunk, leaves = MeshBuilder(), MeshBuilder()
    t = np.linspace(0, 1, 6)
    tube(trunk, np.stack([0.5 * t ** 2, 4.9 * t, 0.2 * t], 1), 0.23 - 0.1 * t, sides=7, v_scale=0.5)
    for a in (0.3, 2.3, 4.4):
        tube(trunk, [(0.3, 3.9, 0.1), (0.5 + np.cos(a) * 1.3, 5.2, 0.2 + np.sin(a) * 1.3)], [0.11, 0.05], sides=5)
    crown = np.array([0.5, 5.5, 0.2])
    for k in range(22):
        a = k * 2.399
        r = 2.3 * np.sqrt((k + 0.5) / 22)
        c = crown + [np.cos(a) * r, 0.7 * (1 - (r / 2.3) ** 2) + RNG.uniform(-0.2, 0.25), np.sin(a) * r]
        yaw = RNG.uniform(0, np.pi * 2)
        n = (c - crown) * [0.5, 1, 0.5] + [0, 1.1, 0]
        flat_r = np.array([np.cos(yaw), RNG.uniform(-0.15, 0.15), np.sin(yaw)]) * 1.8
        flat_u = np.array([-np.sin(yaw) * 0.9, RNG.uniform(0.2, 0.55), np.cos(yaw) * 0.9]) * 1.4
        card(leaves, c, flat_r, flat_u, normal=n)
        side = np.array([np.cos(yaw + 1.3), 0, np.sin(yaw + 1.3)]) * 1.7
        card(leaves, c + [0, 0.1, 0], side, (0, 1.05, 0), normal=n)
    stats["Pine"] = prop(g, "Pine", [(trunk, pine_bark), (leaves, pine)])

    # pedra
    b = MeshBuilder()
    blob(b, (0, 0.28, 0), (1.0, 0.62, 0.85), subdivisions=2, noise=0.22, seed=3)
    stats["Rock"] = prop(g, "Rock", [(b, rock)])

    # poste de luz (braço para -X)
    b, l = MeshBuilder(), MeshBuilder()
    tube(b, [(0, 0, 0), (0, 3.4, 0), (0, 6.2, 0), (-0.25, 6.75, 0), (-0.8, 7.0, 0), (-1.6, 7.0, 0)],
         [0.11, 0.09, 0.075, 0.07, 0.06, 0.055], sides=7)
    add_box(b, (-1.75, 6.98, 0), (0.55, 0.14, 0.28))
    add_box(l, (-1.75, 6.895, 0), (0.42, 0.04, 0.2))
    stats["Lamp"] = prop(g, "Lamp", [(b, pole), (l, glow)])

    # bandeirola do festival
    b, cloth = MeshBuilder(), MeshBuilder()
    tube(b, [(0, 0, 0), (0, 5.7, 0)], [0.05, 0.035], sides=6)
    xs, ys_ = np.linspace(0.04, 0.95, 6), np.linspace(2.35, 5.6, 12)
    pos, uv, col = [], [], []
    for y in ys_:
        for x in xs:
            pos.append((x, y, 0.0))
            uv.append(((x - 0.04) / 0.91, 1 - (y - 2.35) / 3.25))
            col.append(((x - 0.04) / 0.91, 0, 0, 1))
    cloth.add(pos, grid_indices(len(ys_), len(xs), flip=True), uv, col=col, nrm=[(0, 0, 1)] * len(pos))
    stats["Flag"] = prop(g, "Flag", [(b, pole), (cloth, flag)])

    # tenda (frente para -X)
    frame, roof_w, roof_c, wall = MeshBuilder(), MeshBuilder(), MeshBuilder(), MeshBuilder()
    for x in (-2, 2):
        for z in (-2, 2):
            tube(frame, [(x, 0, z), (x, 2.7, z)], [0.05, 0.05], sides=5)
    apex = np.array([0, 4.1, 0])
    corners = [np.array(c) for c in ((-2.2, 2.7, -2.2), (2.2, 2.7, -2.2), (2.2, 2.7, 2.2), (-2.2, 2.7, 2.2))]
    for k in range(4):
        a_, b_ = corners[k], corners[(k + 1) % 4]
        target = roof_w if k % 2 == 0 else roof_c
        n = np.cross(b_ - apex, a_ - apex)
        n /= np.linalg.norm(n)
        if n[1] < 0:
            n = -n
        target.add([apex, b_, a_], [0, 1, 2], [(0.5, 0), (1, 1), (0, 1)], nrm=[n] * 3)
        target.add([a_, b_, b_ - [0, 0.35, 0], a_ - [0, 0.35, 0]], [0, 1, 2, 0, 2, 3],
                   [(0, 0), (1, 0), (1, 1), (0, 1)])
    card(wall, (2.0, 1.45, 0), (0, 0, -3.9), (0, 0.9, 0), normal=(-1, 0, 0))
    add_box(roof_c, (-0.9, 0.5, 0), (0.7, 1.0, 2.6))
    stats["Tent"] = prop(g, "Tent", [(frame, pole), (roof_w, white), (roof_c, coral), (wall, banner)])

    # pórtico do festival (pista ao longo de Z local; quem chega vê a face +Z)
    tr, ban, scr, lamps, lg, trim = (MeshBuilder() for _ in range(6))

    def beam(a, b_, half):
        a, b_ = np.array(a, float), np.array(b_, float)
        d = b_ - a
        length = np.linalg.norm(d)
        d /= length
        side = np.cross(d, [0, 0, 1])
        if np.linalg.norm(side) < 0.1:
            side = np.cross(d, [1, 0, 0])
        side /= np.linalg.norm(side)
        other = np.cross(d, side)
        chords = [side * half + other * half, -side * half + other * half,
                  -side * half - other * half, side * half - other * half]
        for c in chords:
            tube(tr, [a + c, b_ + c], [0.055, 0.055], sides=4)
        n = int(length / (half * 2.1))
        for f in range(4):
            c0, c1 = chords[f], chords[(f + 1) % 4]
            for k in range(n):
                p = a + d * (length * k / n) + (c0 if k % 2 == 0 else c1)
                q = a + d * (length * (k + 1) / n) + (c1 if k % 2 == 0 else c0)
                tube(tr, [p, q], [0.028, 0.028], sides=3)
    for x in (-8.3, 8.3):
        beam((x, 0, 0), (x, 9.0, 0), 0.5)
        add_box(trim, (x, 0.2, 0), (1.7, 0.4, 1.7))
    beam((-8.8, 8.2, 0), (8.8, 8.2, 0), 0.55)
    for face in (1, -1):
        card(ban, (0, 8.15, 0.64 * face), (9.6 * face, 0, 0), (0, 1.8, 0), normal=(0, 0, face))
    add_box(trim, (0, 11.0, 0.0), (6.9, 3.65, 0.3))
    card(scr, (0, 11.0, 0.17), (6.4, 0, 0), (0, 3.2, 0), normal=(0, 0, 1))
    for x in (-3.0, 3.0):
        tube(tr, [(x, 8.7, 0), (x, 9.3, 0)], [0.09, 0.09], sides=5)
    for k in range(10):
        x = -6.75 + k * 1.5
        add_box(lamps, (x, 7.42, 0.35), (0.3, 0.26, 0.34))
        add_box(lg, (x, 7.27, 0.35), (0.22, 0.04, 0.24))
    for x in (-8.3, 8.3):
        for z in (0.56, -0.56):
            card(ban, (x, 4.6, z), (0.9, 0, 0) if z > 0 else (-0.9, 0, 0), (0, 4.6, 0),
                 normal=(0, 0, np.sign(z)), uv=((0.36, 0.72), (0.64, 0.72), (0.64, 0.02), (0.36, 0.02)))
    stats["Portal"] = prop(g, "Portal", [(tr, truss), (ban, banner), (scr, screen), (lamps, pole),
                                         (lg, glow), (trim, pole)])

    # barreira de concreto com publicidade (pista no lado -X)
    body, sign = MeshBuilder(), MeshBuilder()
    profile = [(-0.3, 0), (-0.26, 0.12), (-0.11, 0.3), (-0.08, 0.8), (0.08, 0.8), (0.11, 0.3), (0.26, 0.12), (0.3, 0)]
    for k in range(len(profile) - 1):
        (x0, y0), (x1, y1) = profile[k], profile[k + 1]
        body.add([(x0, y0, -0.97), (x0, y0, 0.97), (x1, y1, 0.97), (x1, y1, -0.97)], [0, 1, 2, 0, 2, 3],
                 [(0, y0), (1, y0), (1, y1), (0, y1)])
    for z, flip in ((-0.97, False), (0.97, True)):
        cap = [(x, y, z) for x, y in profile]
        idx = []
        for k in range(1, len(profile) - 1):
            idx.extend([0, k, k + 1] if flip else [0, k + 1, k])
        body.add(cap, idx, [(x, y) for x, y in profile])
    card(sign, (-0.112, 0.55, 0), (0, 0, 1.8), (0.008, 0.44, 0), normal=(-1, 0.05, 0))
    stats["Barrier"] = prop(g, "Barrier", [(body, concrete), (sign, ad)])

    # placa de curva (face +Z)
    post, face = MeshBuilder(), MeshBuilder()
    for x in (-0.45, 0.45):
        tube(post, [(x, 0, -0.04), (x, 1.5, -0.04)], [0.04, 0.04], sides=5)
    card(face, (0, 1.4, 0), (1.45, 0, 0), (0, 0.72, 0), normal=(0, 0, 1))
    add_box(post, (0, 1.4, -0.035), (1.5, 0.78, 0.04))
    stats["Chevron"] = prop(g, "Chevron", [(post, pole), (face, chevron)])

    for k in range(3):
        b = MeshBuilder()
        blob(b, (0, 0, 0), (60 + 25 * k, 17 + 7 * k, 34 + 9 * k), subdivisions=3, noise=0.28, seed=40 + k)
        stats[f"Island{k}"] = prop(g, f"Island{k}", [(b, island)])

    g.save(ROOT / "assets" / "models" / "props.glb")
    print("objetos (triângulos):", stats)


# --------------------------------------------------------------------- posições
def place(mesh_height):
    out: dict[str, dict[str, list]] = {}
    rng = np.random.default_rng(7)

    def add(kind, sector, x, y, z, yaw, scale=1.0):
        out.setdefault(kind, {}).setdefault(str(sector), []).append(
            [round(float(v), 3) for v in (x, y, z, yaw, scale)])

    def scatter(kind, count, off_min, off_max, sector_len, scale=(0.8, 1.2), bias=1.0,
                min_height=1.3, clear=0.0, where=None, sink=0.08, min_gap=0.0):
        placed, tries, taken = 0, 0, []
        while placed < count and tries < count * 12:
            tries += 1
            i = int(rng.integers(N))
            if where is not None and not where(i):
                continue
            side = rng.choice((-1, 1))
            off = off_min + (off_max - off_min) * rng.random() ** bias
            p = C[i] + R[i] * side * (HW[i] + SHOULDER + off) + T[i] * rng.uniform(-1, 1)
            d, j = TREE.query([p[0], p[2]])
            if d < HW[j] + SHOULDER + max(off_min - 0.3, clear):
                continue
            h = mesh_height(p[0], p[2])
            if h is None or h < min_height:
                continue
            if min_gap and taken and np.min(np.linalg.norm(np.array(taken) - p[[0, 2]], axis=1)) < min_gap:
                continue
            taken.append(p[[0, 2]].copy())
            add(kind, int(i * STEP // sector_len), p[0], h - sink, p[2], rng.uniform(0, 6.283), rng.uniform(*scale))
            placed += 1
        return placed

    coastal = lambda i: not (600 < i * STEP < 1900)
    hills = lambda i: 700 < i * STEP < 2000
    counts = {
        "Palm": scatter("Palm", 230, 2.0, 16, 250, (0.8, 1.25), 1.4, where=coastal, clear=1.6, min_gap=4.5),
        "Palm2": scatter("Palm", 60, 4.0, 40, 250, (0.7, 1.1), 1.0, clear=2.5, min_gap=5.0),
        "Pine": scatter("Pine", 330, 4.0, 60, 250, (0.8, 1.35), 1.3, where=hills, clear=3.0, min_gap=4.0),
        "Pine2": scatter("Pine", 90, 14.0, 80, 250, (0.8, 1.2), clear=8, min_gap=5.0),
        "Bush": scatter("Bush", 1300, 1.6, 45, 208, (0.6, 1.5), 1.6, min_height=1.6, clear=1.2),
        "Grass": scatter("Grass", 5200, 0.25, 11, 104, (0.7, 1.5), 1.5, min_height=1.8, clear=0.15, sink=0.04),
        "Rock": scatter("Rock", 260, 2.0, 38, 250, (0.35, 2.1), 1.2, min_height=-0.6, clear=2.2, sink=0.2),
    }

    s_of = lambda s: int(round((s % LEN) / STEP)) % N

    def on_side(s, side, off, lift=0.0):
        i = s_of(s)
        p = C[i] + R[i] * side * (HW[i] + off)
        h = mesh_height(p[0], p[2]) if off > SHOULDER else road_point(i, side * (HW[i] + off))[1]
        if h is None:
            h = C[i, 1]
        return i, p[0], h + lift, p[2]

    yaw_of = lambda i: float(np.arctan2(-T[i, 0], -T[i, 2]))     # -Z local aponta para a frente

    i = s_of(0.0)
    add("Portal", 0, C[i, 0], C[i, 1] - 0.05, C[i, 2], yaw_of(i))
    for s in np.arange(30, LEN, 44):
        i = s_of(s)
        if DIRT[i] < 0.1 and (s > 2100 or s < 620) and abs(CURV[i]) < 1 / 70:
            _, x, y, z = on_side(s, 1, 2.6)
            add("Lamp", 0, x, y - 0.05, z, yaw_of(i))
    for s in list(np.arange(-90, -6, 9)) + list(np.arange(10, 130, 9)):
        for side in (-1, 1):
            i, x, y, z = on_side(s, side, 2.3)
            add("Flag", 0, x, y - 0.1, z, yaw_of(i) + (0 if side > 0 else np.pi))
    for k, s in enumerate((-72, -58, -44, -30, 18, 32, 46, 60)):
        i, x, y, z = on_side(s, 1, 9.0)
        add("Tent", 0, x, y - 0.1, z, yaw_of(i))
    for s in np.arange(-86, 66, 2.0):
        i, x, y, z = on_side(s, 1, 1.75)
        add("Barrier", 0, x, y - 0.06, z, yaw_of(i))
    for a, b in runs((np.abs(CURV) > 1 / 75).tolist()):
        if b - a < 8:
            continue
        for frac in (0.3, 0.55, 0.8):
            i = int(a + (b - a) * frac) % N
            side = -1 if CURV[i] > 0 else 1
            _, x, y, z = on_side(i * STEP, side, 2.4)
            turn_right = CURV[i] > 0
            add("Chevron", 0, x, y - 0.1, z, yaw_of(i), 1.0 if turn_right else -1.0)
    for k, (x, z) in enumerate(((-700, 520), (-260, 760), (240, 640), (-1050, 40), (-900, -360), (640, 560))):
        add(f"Island{k % 3}", 0, x, -3.0, z, k * 1.3, 1.0 + 0.3 * (k % 2))

    (ROOT / "assets" / "data" / "placements.json").write_text(json.dumps(out, separators=(",", ":")))
    print("posições:", counts, {k: sum(map(len, v.values())) for k, v in out.items()})


def main():
    (ROOT / "assets" / "models").mkdir(parents=True, exist_ok=True)
    margin = min(float(inland(C[i, 0], C[i, 2])) - HW[i] - SHOULDER for i in range(N))
    print(f"folga mínima entre acostamento e mar: {margin:.1f} m")
    height = build_terrain()
    build_road()
    build_barriers()
    build_props()
    place(height)


if __name__ == "__main__":
    main()
