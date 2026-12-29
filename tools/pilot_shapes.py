"""Anatomia e roupa da piloto original "Nara": juntas e primitivas SDF.

Personagem em pé, de frente para +Z, em A-pose; a esquerda dela é +X. Metros.
"""
from __future__ import annotations

import numpy as np

from sdf import chain, custom, ellipsoid, rbox, round_cone, sphere

ARM_DIR = np.array([0.7071, -0.7071, 0.0])


def _mirror(p, s):
    return (p[0] * s, p[1], p[2])


# nome, pai, posição (lado esquerdo; o direito é espelhado)
_CENTER = [
    ("Hips", None, (0, 0.945, -0.005)),
    ("Spine", "Hips", (0, 1.040, -0.010)),
    ("Spine01", "Spine", (0, 1.160, -0.014)),
    ("Spine02", "Spine01", (0, 1.280, -0.018)),
    ("neck", "Spine02", (0, 1.425, -0.012)),
    ("Head", "neck", (0, 1.515, 0.000)),
    ("head_end", "Head", (0, 1.750, -0.005)),
    ("headfront", "Head", (0, 1.600, 0.100)),
]
SHOULDER = np.array([0.168, 1.385, -0.018])
ELBOW = SHOULDER + 0.275 * ARM_DIR
WRIST = ELBOW + 0.245 * np.array([0.7040, -0.7040, 0.0920])
HIP = np.array([0.088, 0.915, -0.002])
KNEE = np.array([0.102, 0.505, 0.006])
ANKLE = np.array([0.106, 0.100, -0.012])
TOE = np.array([0.108, 0.035, 0.105])
_SIDES = [
    ("Shoulder", "Spine02", (0.025, 1.400, -0.020)),
    ("Arm", "Shoulder", tuple(SHOULDER)),
    ("ForeArm", "Arm", tuple(ELBOW)),
    ("Hand", "ForeArm", tuple(WRIST)),
    ("UpLeg", "Hips", tuple(HIP)),
    ("Leg", "UpLeg", tuple(KNEE)),
    ("Foot", "Leg", tuple(ANKLE)),
    ("ToeBase", "Foot", tuple(TOE)),
]


def joints():
    out = [(n, p, np.array(q, float)) for n, p, q in _CENTER]
    for side, s in (("Left", 1), ("Right", -1)):
        for name, parent, pos in _SIDES:
            parent_name = parent if parent in ("Spine02", "Hips") else side + parent
            out.append((side + name, parent_name, np.array(_mirror(pos, s), float)))
    assert len(out) == 24
    return out


def hand_frame(s):
    """Eixos da mão em A-pose: dedos, normal da palma e lado do polegar."""
    d = np.array([0.7040 * s, -0.7040, 0.0920])
    d /= np.linalg.norm(d)
    thumb = np.array([0.0, 0.0, 1.0])
    thumb -= d * (thumb @ d)
    thumb /= np.linalg.norm(thumb)
    palm = np.cross(d, thumb) * s        # palma voltada para baixo e para dentro
    return d, palm, thumb


def sole(s):
    """Sola que acompanha o contorno da bota: cápsula no plano do chão, extrudada em Y."""
    heel, ball = np.array([0.108 * s, -0.020]), np.array([0.109 * s, 0.114])
    r_heel, r_ball, half, round_ = 0.046, 0.051, 0.014, 0.008

    def fn(x, y, z):
        d = ball - heel
        t = np.clip(((x - heel[0]) * d[0] + (z - heel[1]) * d[1]) / (d @ d), 0.0, 1.0)
        flat = np.hypot(x - heel[0] - t * d[0], z - heel[1] - t * d[1]) - (r_heel + (r_ball - r_heel) * t)
        a, b = flat + round_, np.abs(y - half) - half + round_
        return np.hypot(np.maximum(a, 0), np.maximum(b, 0)) + np.minimum(np.maximum(a, b), 0) - round_

    x = 0.108 * s
    return custom(fn, (x - 0.06, 0.0, -0.07), (x + 0.06, 0.03, 0.17), k=0.002)


def body():
    prims = []

    def add(p, bone, tag="suit"):
        for q in (p if isinstance(p, list) else [p]):
            q.bone, q.tag = bone, tag
            prims.append(q)

    add(ellipsoid((0, 0.945, -0.006), (0.141, 0.102, 0.106), k=0.03), "Hips")
    for s in (1, -1):
        add(ellipsoid((0.060 * s, 0.908, -0.036), (0.074, 0.082, 0.070), k=0.03), "Hips")
    add(ellipsoid((0, 1.070, -0.006), (0.124, 0.112, 0.087), k=0.035), "Spine")
    add(ellipsoid((0, 1.210, -0.012), (0.132, 0.125, 0.092), k=0.035), "Spine01")
    add(ellipsoid((0, 1.312, -0.016), (0.158, 0.108, 0.096), k=0.035), "Spine02")
    for s in (1, -1):
        add(ellipsoid((0.058 * s, 1.268, 0.040), (0.058, 0.055, 0.048), k=0.035), "Spine02")
    add(round_cone((0, 1.405, -0.016), (0, 1.466, -0.008), 0.062, 0.054, k=0.015), "Spine02", "collar")
    add(custom(lambda x, y, z: np.sqrt(x * x + (z + 0.006) ** 2) - 0.0465, (-0.05, 1.40, -0.06), (0.05, 1.56, 0.05),
               sub=True, k=0.004), "Spine02", "collar")
    # cinto: uma faixa levemente saliente em volta da cintura
    belt = ellipsoid((0, 1.052, -0.006), (0.131, 0.118, 0.095))
    add(custom(lambda x, y, z: np.maximum(belt.fn(x, y, z), np.abs(y - 1.030) - 0.019), (-0.14, 1.00, -0.11),
               (0.14, 1.06, 0.10), k=0.002), "Spine", "belt")

    for side, s in (("Left", 1), ("Right", -1)):
        sh, el, wr = (np.array(_mirror(p, s)) for p in (SHOULDER, ELBOW, WRIST))
        add(round_cone((0, 1.392, -0.024), (0.155 * s, 1.382, -0.020), 0.058, 0.048, k=0.03), side + "Shoulder")
        add(round_cone((0, 1.450, -0.024), (0.105 * s, 1.402, -0.022), 0.040, 0.034, k=0.03), side + "Shoulder")
        add(ellipsoid((0.176 * s, 1.374, -0.018), (0.052, 0.056, 0.050), k=0.025), side + "Arm")
        add(round_cone(sh, el, 0.047, 0.035, k=0.018), side + "Arm")
        add(sphere(el, 0.036, k=0.012), side + "ForeArm")
        add(round_cone(el, wr, 0.037, 0.026, k=0.012), side + "ForeArm")
        d, palm, thumb = hand_frame(s)
        add(round_cone(wr - d * 0.035, wr + d * 0.004, 0.030, 0.0285, k=0.004), side + "Hand", "glove")
        add(rbox(wr + d * 0.043, (0.045, 0.0145, 0.036), 0.013, axes=(d, palm, thumb), k=0.008), side + "Hand", "glove")
        for f, (offset, length) in enumerate(((0.027, 0.034), (0.009, 0.038), (-0.009, 0.036), (-0.0265, 0.029))):
            root = wr + d * 0.082 + thumb * offset
            bend1 = d * np.cos(0.42) + palm * np.sin(0.42)
            bend2 = d * np.cos(1.00) + palm * np.sin(1.00)
            mid = root + bend1 * length
            add(chain([root, mid, mid + bend2 * length * 0.72], [0.0094, 0.0087, 0.0080], k=0.003),
                side + "Hand", "glove")
        base = wr + d * 0.022 + thumb * 0.028
        t1 = d * 0.62 + thumb * 0.62 + palm * 0.30
        mid = base + t1 / np.linalg.norm(t1) * 0.034
        t2 = d * 0.85 + thumb * 0.15 + palm * 0.45
        add(chain([base, mid, mid + t2 / np.linalg.norm(t2) * 0.027], [0.0125, 0.0105, 0.0090], k=0.008),
            side + "Hand", "glove")

        hip, knee, ankle = (np.array(_mirror(p, s)) for p in (HIP, KNEE, ANKLE))
        add(round_cone(hip, knee, 0.077, 0.049, k=0.02), side + "UpLeg")
        add(ellipsoid((0.102 * s, 0.502, 0.010), (0.049, 0.056, 0.051), k=0.015), side + "Leg")
        add(round_cone(knee, (0.106 * s, 0.14, -0.012), 0.048, 0.037, k=0.015), side + "Leg")
        add(ellipsoid((0.104 * s, 0.385, -0.018), (0.044, 0.092, 0.045), k=0.025), side + "Leg")
        add(round_cone((0.106 * s, 0.200, -0.012), (0.107 * s, 0.075, -0.012), 0.043, 0.047, k=0.006),
            side + "Foot", "boot")
        add(rbox((0.108 * s, 0.052, 0.030), (0.047, 0.040, 0.092), 0.030, k=0.012), side + "Foot", "boot")
        add(ellipsoid((0.109 * s, 0.046, 0.112), (0.049, 0.036, 0.056), k=0.015), side + "ToeBase", "boot")
        add(sole(s), side + "Foot", "sole")
    return prims


# ------------------------------------------------------------------- cabeça

EYE_X, EYE_Y, EYE_Z, EYE_R = 0.0305, 1.6065, 0.0595, 0.0128


def head():
    prims = []

    def add(p, tag="skin"):
        for q in (p if isinstance(p, list) else [p]):
            q.tag, q.bone = tag, "Head"
            prims.append(q)

    add(round_cone((0, 1.405, -0.014), (0, 1.555, 0.002), 0.044, 0.042, k=0.012))
    add(ellipsoid((0, 1.636, -0.008), (0.0745, 0.090, 0.090), k=0.02))
    add(ellipsoid((0, 1.592, 0.018), (0.062, 0.068, 0.061), k=0.02))
    add(ellipsoid((0, 1.657, 0.026), (0.056, 0.048, 0.053), k=0.02))
    for s in (1, -1):
        add(chain([(0.047 * s, 1.580, 0.006), (0.027 * s, 1.550, 0.044), (0.006 * s, 1.540, 0.061)],
                  [0.021, 0.0175, 0.016], k=0.018))
        add(ellipsoid((0.037 * s, 1.589, 0.050), (0.025, 0.020, 0.022), k=0.015))
        add(round_cone((0.012 * s, 1.627, 0.072), (0.047 * s, 1.626, 0.058), 0.0075, 0.0058, k=0.012))
    add(round_cone((0, 1.618, 0.0755), (0, 1.585, 0.0915), 0.0056, 0.0082, k=0.009))
    add(sphere((0, 1.5805, 0.0892), 0.0102, k=0.007))
    for s in (1, -1):
        add(sphere((0.0105 * s, 1.5775, 0.0805), 0.0076, k=0.006))
        # órbita: recorte amendoado por onde o olho aparece, depois as pálpebras
        add(ellipsoid((EYE_X * s, EYE_Y, 0.083), (0.0142, 0.0085, 0.024), sub=True, k=0.005))
        add(sphere((EYE_X * s, EYE_Y, EYE_Z), EYE_R + 0.0004, sub=True, k=0.001))
    for s in (1, -1):
        x = EYE_X * s
        add(chain([(x - 0.0135 * s, EYE_Y + 0.0015, 0.0712), (x, EYE_Y + 0.0087, 0.0742),
                   (x + 0.0140 * s, EYE_Y + 0.0030, 0.0684)], [0.0026, 0.0030, 0.0024], k=0.003), "lid")
        add(chain([(x - 0.0130 * s, EYE_Y - 0.0012, 0.0710), (x, EYE_Y - 0.0079, 0.0722),
                   (x + 0.0135 * s, EYE_Y + 0.0002, 0.0680)], [0.0021, 0.0024, 0.0020], k=0.003), "lid")
    # boca
    for s in (1, -1):
        add(chain([(0, 1.5565, 0.0814), (0.0068 * s, 1.5579, 0.0813), (0.0188 * s, 1.5528, 0.0728)],
                  [0.0040, 0.0041, 0.0021], k=0.004), "lips")
        add(chain([(0, 1.5482, 0.0797), (0.0075 * s, 1.5484, 0.0786), (0.0176 * s, 1.5512, 0.0727)],
                  [0.0050, 0.0046, 0.0022], k=0.004), "lips")
    add(round_cone((-0.0175, 1.5528, 0.0855), (0.0175, 1.5528, 0.0855), 0.0011, 0.0011, sub=True, k=0.0022))
    for s in (1, -1):
        add(ellipsoid((0.0755 * s, 1.600, -0.010), (0.0105, 0.028, 0.019), k=0.008))
        add(sphere((0.087 * s, 1.601, -0.005), 0.0095, sub=True, k=0.004))
    return prims


def hair():
    """Cabelo cacheado: uma base rente ao crânio, centenas de cachos e um coque alto."""
    prims = []

    def add(p, tag="hair"):
        p.tag, p.bone = tag, "Head"
        prims.append(p)

    base = ellipsoid((0, 1.642, -0.018), (0.082, 0.092, 0.093))

    def cap(x, y, z):
        # recorta o rosto e a nuca: linha do cabelo sobe na testa
        face = np.maximum(z - (0.028 + np.maximum(y - 1.654, 0) * 2.2), (1.684 - y) * 0.9)
        low = 1.578 - y + np.maximum(z + 0.04, 0) * 0.9
        return np.maximum(np.maximum(base.fn(x, y, z), face), low)

    add(custom(cap, (-0.09, 1.54, -0.12), (0.09, 1.74, 0.08), k=0.004))
    rng = np.random.default_rng(5)
    count = 520
    golden = np.pi * (3 - 5 ** 0.5)
    for i in range(count):
        v = 1 - 2 * (i + 0.5) / count
        r = (1 - v * v) ** 0.5
        a = golden * i
        unit = np.array([np.cos(a) * r, v, np.sin(a) * r])
        c = np.array([0, 1.646, -0.020]) + unit * np.array([0.089, 0.099, 0.099]) * rng.uniform(0.97, 1.09)
        x, y, z = c
        front = z > 0.034 + max(y - 1.684, 0) * 1.6
        if (front and y < 1.696) or y < 1.566 + max(z + 0.05, 0) * 1.0:
            continue
        if z > -0.002 and y < 1.640 and abs(x) > 0.05:
            continue  # deixa as orelhas de fora
        add(sphere(c, rng.uniform(0.0105, 0.0158), k=0.0045))
    # coque alto
    bun = np.array([0, 1.748, -0.058])
    add(sphere(bun, 0.046, k=0.008))
    for i in range(130):
        v = 1 - 2 * (i + 0.5) / 130
        r = (1 - v * v) ** 0.5
        unit = np.array([np.cos(golden * i) * r, v, np.sin(golden * i) * r])
        add(sphere(bun + unit * rng.uniform(0.046, 0.056), rng.uniform(0.010, 0.015), k=0.0045))
    return prims


def helmet():
    """Capacete aberto (usado só dentro do carro)."""
    center = (0, 1.640, -0.016)
    outer = ellipsoid(center, (0.112, 0.122, 0.126))
    inner = ellipsoid(center, (0.101, 0.111, 0.115))
    mouth = ellipsoid((0, 1.592, 0.105), (0.078, 0.074, 0.085))

    def shell(x, y, z):
        d = np.maximum(outer.fn(x, y, z), -inner.fn(x, y, z))
        d = np.maximum(d, -mouth.fn(x, y, z))
        return np.maximum(d, 1.548 - y + np.maximum(z, 0) * 0.55)

    part = custom(shell, (-0.125, 1.50, -0.15), (0.125, 1.775, 0.115), k=0.0)
    part.tag, part.bone = "shell", "Head"
    visor_o = ellipsoid(center, (0.118, 0.128, 0.133))
    visor_i = ellipsoid(center, (0.112, 0.122, 0.127))

    def visor(x, y, z):
        d = np.maximum(visor_o.fn(x, y, z), -visor_i.fn(x, y, z))
        band = np.maximum(np.abs(y - (1.690 + np.abs(x) * -0.10)) - 0.023, 0.035 - z)
        return np.maximum(d, band)

    lens = custom(visor, (-0.13, 1.64, 0.0), (0.13, 1.73, 0.13), k=0.0)
    lens.tag, lens.bone = "visor", "Head"
    straps = []
    for s in (1, -1):
        for q in chain([(0.098 * s, 1.572, -0.004), (0.055 * s, 1.528, 0.040), (0.0, 1.520, 0.062)],
                       [0.0065, 0.0065, 0.0065], k=0.002):
            q.tag, q.bone = "strap", "Head"
            straps.append(q)
    return [part, lens] + straps
