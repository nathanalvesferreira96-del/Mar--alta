"""Gera a piloto original "Nara": malha por SDF, rig de 24 juntas e texturas PBR.

    python3 tools/gen_pilot.py            # malha + texturas (alguns minutos)
    python3 tools/gen_pilot.py --fast     # texturas pequenas, para iterar

Saída: assets/models/pilot.glb e assets/pilot/nara_{albedo,normal,orm}.png
(albedo e normal em 4096, ORM em 2048; a importação para celular limita a 2048).
"""
from __future__ import annotations

import sys
from pathlib import Path

import fast_simplification
import numpy as np
import xatlas
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage, sparse

import pilot_shapes as shapes
import sdf
from glb import GLB, tangents, vertex_normals

ROOT = Path(__file__).resolve().parents[1]
FAST = "--fast" in sys.argv
SIZE = 1024 if FAST else 4096
JOINTS = shapes.joints()
BONE = {name: i for i, (name, _, _) in enumerate(JOINTS)}


# ------------------------------------------------------------------ malhas

def simplified(verts, faces, target):
    if len(faces) > target:
        verts, faces = fast_simplification.simplify(verts.astype(np.float32), faces.astype(np.int32),
                                                    target_reduction=1.0 - target / len(faces))
    faces = np.asarray(faces, np.int64)
    used = np.unique(faces)
    remap = np.full(len(verts), -1)
    remap[used] = np.arange(len(used))
    return np.asarray(verts, np.float32)[used], remap[faces]


def uv_sphere(center, radius, rows=10, cols=16):
    verts, faces = [], []
    for r in range(rows + 1):
        t = np.pi * r / rows
        for c in range(cols):
            a = 2 * np.pi * c / cols
            verts.append(np.add(center, radius * np.array([np.sin(t) * np.sin(a), np.cos(t), np.sin(t) * np.cos(a)])))
    for r in range(rows):
        for c in range(cols):
            a, b = r * cols + c, r * cols + (c + 1) % cols
            d, e = a + cols, b + cols
            if r > 0:
                faces.append((a, d, b))
            if r < rows - 1:
                faces.append((b, d, e))
    return np.array(verts, np.float32), np.array(faces, np.int64)


def build_meshes():
    """Lista de (nome, vértices, faces, primitivas, escala no atlas)."""
    out = []
    body = shapes.body()
    v, f = sdf.mesh(body, 0.0027 if not FAST else 0.0045)
    v, f = simplified(v, f, 11000)
    out.append(("Body", v, f, body, 1.0))

    head = shapes.head()
    v, f = sdf.mesh(head, 0.0012 if not FAST else 0.002)
    v, f = simplified(v, f, 6000)
    out.append(("Head", v, f, head, 2.4))

    eyes_v, eyes_f = [], []
    for s in (1, -1):
        ev, ef = uv_sphere((shapes.EYE_X * s, shapes.EYE_Y, shapes.EYE_Z), shapes.EYE_R)
        eyes_f.append(ef + sum(len(x) for x in eyes_v))
        eyes_v.append(ev)
    out.append(("Eyes", np.concatenate(eyes_v), np.concatenate(eyes_f), None, 5.0))

    hair = shapes.hair()
    v, f = sdf.mesh(hair, 0.0021 if not FAST else 0.0035)
    v, f = simplified(v, f, 6800)
    out.append(("Hair", v, f, hair, 0.8))

    helmet = shapes.helmet()
    v, f = sdf.mesh(helmet, 0.0024 if not FAST else 0.004)
    v, f = simplified(v, f, 2200)
    out.append(("Helmet", v, f, helmet, 0.7))
    return out


def unwrap(meshes):
    atlas = xatlas.Atlas()
    normals = []
    for _, v, f, _, scale in meshes:
        n = vertex_normals(v, f.reshape(-1))
        normals.append(n)
        atlas.add_mesh((v * scale).astype(np.float32), f.astype(np.uint32), n.astype(np.float32))
    pack = xatlas.PackOptions()
    pack.resolution = 4096
    pack.padding = 6
    pack.bilinear = True
    chart = xatlas.ChartOptions()
    chart.max_iterations = 2
    atlas.generate(chart, pack)
    assert atlas.atlas_count == 1, f"atlas em {atlas.atlas_count} páginas"
    result = []
    for i, (name, v, f, prims, _) in enumerate(meshes):
        mapping, index, uv = atlas[i]
        mapping = mapping.astype(np.int64)
        nv, nn = v[mapping], normals[i][mapping]
        uv = uv.astype(np.float64)
        faces = index.astype(np.int64)
        tan = tangents(nv, nn, uv, faces.reshape(-1))
        result.append({"name": name, "pos": nv.astype(np.float32), "nrm": nn.astype(np.float32),
                       "uv": uv.astype(np.float32), "tan": tan, "faces": faces, "prims": prims})
    return result


# ------------------------------------------------------------------ ruído

def _hash(ix, iy, iz, seed):
    n = ix * 374761393 + iy * 668265263 + iz * 1274126177 + seed * 1442695041
    n = (n ^ (n >> 13)) * 1103515245
    return ((n ^ (n >> 16)) & 0xFFFF).astype(np.float32) / 65535.0


def noise3(p, freq, seed=0):
    q = p * freq
    i = np.floor(q).astype(np.int64)
    f = (q - i).astype(np.float32)
    f = f * f * (3 - 2 * f)
    x, y, z = i[:, 0], i[:, 1], i[:, 2]
    fx, fy, fz = f[:, 0], f[:, 1], f[:, 2]
    a = _hash(x, y, z, seed) * (1 - fx) + _hash(x + 1, y, z, seed) * fx
    b = _hash(x, y + 1, z, seed) * (1 - fx) + _hash(x + 1, y + 1, z, seed) * fx
    c = _hash(x, y, z + 1, seed) * (1 - fx) + _hash(x + 1, y, z + 1, seed) * fx
    d = _hash(x, y + 1, z + 1, seed) * (1 - fx) + _hash(x + 1, y + 1, z + 1, seed) * fx
    return (a * (1 - fy) + b * fy) * (1 - fz) + (c * (1 - fy) + d * fy) * fz


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def gauss(x, width):
    return np.exp(-(x / width) ** 2)


# ------------------------------------------------------------------ decalques

def text_mask(lines, size, font_weight=800):
    """Máscara (0..1) com as linhas de texto centralizadas."""
    img = Image.new("L", size, 0)
    draw = ImageDraw.Draw(img)
    for text, cy, px in lines:
        font = ImageFont.truetype(str(ROOT / "assets/fonts/Montserrat.ttf"), px)
        font.set_variation_by_axes([font_weight])
        draw.text((size[0] / 2, cy), text, font=font, fill=255, anchor="mm")
    return np.asarray(img, np.float32) / 255.0


DECAL_BACK = text_mask([("MARÉ ALTA", 70, 92), ("07", 230, 190)], (640, 340))
DECAL_CHEST = text_mask([("MARÉ", 42, 72)], (256, 84))


def sample_decal(mask, x, y, x0, x1, y0, y1, mirror=False):
    u = (x - x0) / (x1 - x0)
    if mirror:
        u = 1.0 - u
    v = (y1 - y) / (y1 - y0)
    inside = (u >= 0) & (u < 1) & (v >= 0) & (v < 1)
    out = np.zeros(len(x), np.float32)
    h, w = mask.shape
    out[inside] = mask[(v[inside] * h).astype(int), (u[inside] * w).astype(int)]
    return out


# ------------------------------------------------------------------ materiais

TEAL = (17, 100, 108)
TEAL_DARK = (10, 68, 76)
SAND = (202, 172, 128)
CORAL = (228, 94, 70)
WHITE = (228, 224, 214)
CHARCOAL = (34, 34, 38)
SOLE = (170, 146, 112)
SKIN = (146, 94, 68)


def paint(color, mask, value):
    """Mistura `value` em `color` onde `mask` (0..1)."""
    m = np.clip(mask, 0, 1)[:, None]
    color[:] = color * (1 - m) + np.asarray(value, np.float32) * m


def limb(p, a, b):
    """Parâmetro ao longo do eixo a-b, vetor radial e distância ao eixo."""
    ab = b - a
    length = np.linalg.norm(ab)
    u = ab / length
    t = (p - a) @ u
    radial = p - a - np.clip(t, 0, length)[:, None] * u
    d = np.linalg.norm(radial, axis=1)
    return t, radial / np.maximum(d, 1e-9)[:, None], d, length


class BodyRules:
    """Pintura e relevo do macacão; `tag`/`bone` vêm da primitiva mais próxima."""

    def __init__(self, tags, bones):
        self.tags, self.bones = np.asarray(tags), np.asarray(bones)

    def groups(self, idx):
        tag = self.tags[idx]
        bone = self.bones[idx]
        side = np.where(np.char.startswith(bone, "Left"), 1.0, -1.0).astype(np.float32)
        arm = np.isin(bone, ["LeftArm", "RightArm", "LeftForeArm", "RightForeArm"])
        leg = np.isin(bone, ["LeftUpLeg", "RightUpLeg", "LeftLeg", "RightLeg"])
        torso = ~arm & ~leg
        return tag, bone, side, arm, leg, torso

    def limb_coords(self, p, side, joint_a, joint_b):
        a = np.array(joint_a, float)
        b = np.array(joint_b, float)
        q = p.copy()
        q[:, 0] *= side          # espelha o lado direito sobre o esquerdo
        return limb(q, a, b) + (q,)

    def height(self, p, idx):
        """Relevo em metros (vira o detalhe do mapa normal)."""
        tag, bone, side, arm, leg, torso = self.groups(idx)
        x, y, z = p[:, 0], p[:, 1], p[:, 2]
        h = noise3(p, 560.0, 1) * 0.00016 + noise3(p, 150.0, 2) * 0.00022
        suit = (tag == "suit") | (tag == "collar")

        # dobras do tecido nos cotovelos, joelhos, cintura e virilha
        for joint, span, amp, mask in ((shapes.ELBOW, 0.050, 0.0017, arm), (shapes.KNEE, 0.062, 0.0019, leg)):
            d = np.stack([x * side - joint[0], y - joint[1], z - joint[2]], axis=1)
            along = d[:, 1]
            wave = np.sin(2 * np.pi * along / 0.021 + 5.0 * noise3(p, 34.0, 3))
            h += amp * wave * gauss(np.linalg.norm(d, axis=1), span) * mask
        waist = gauss(y - 1.085, 0.040) * torso * suit
        h += 0.0016 * np.sin(2 * np.pi * y / 0.024 + 6.0 * noise3(p, 30.0, 4)) * waist * smooth(0.02, 0.06, np.abs(x))
        h += 0.0022 * (noise3(p, 24.0, 5) - 0.5) * suit

        # costuras: sulcos nas divisas de cor
        yoke = 1.292 + 0.55 * np.minimum(np.abs(x), 0.09)
        h -= 0.0011 * gauss(y - yoke, 0.0022) * torso * (tag == "suit")
        h -= 0.0009 * gauss(np.abs(x) - 0.094, 0.0020) * torso * (tag == "suit") * (y < 1.27) * (y > 1.05)
        # zíper central com dentes
        front = (z > 0.02) & torso & suit & (y > 1.05) & (y < 1.462)
        h += front * (0.0016 * gauss(x, 0.0042) * (0.75 + 0.25 * np.sign(np.sin(2 * np.pi * y / 0.0042)))
                      - 0.0010 * gauss(np.abs(x) - 0.0095, 0.0018))
        # luvas: gomos nos nós dos dedos
        glove = tag == "glove"
        if glove.any():
            h += glove * (noise3(p, 420.0, 6) * 0.00020
                          + 0.0012 * np.clip(np.sin(2 * np.pi * z / 0.018), 0, 1) * gauss(y - 0.962, 0.012))
        # botas: cadarço e sola com ranhuras
        boot = tag == "boot"
        h += boot * (noise3(p, 300.0, 7) * 0.00025
                     + 0.0015 * np.abs(np.sin(2 * np.pi * y / 0.022)) * gauss(np.abs(x) - 0.107, 0.014)
                     * (z > 0.0) * (y > 0.075))
        h += (tag == "sole") * 0.0018 * np.sign(np.sin(2 * np.pi * z / 0.022)) * (y < 0.012)
        return h.astype(np.float32)

    def albedo(self, p, n, idx):
        tag, bone, side, arm, leg, torso = self.groups(idx)
        x, y, z = p[:, 0], p[:, 1], p[:, 2]
        count = len(p)
        color = np.tile(np.array(TEAL, np.float32), (count, 1))
        rough = np.full(count, 0.74, np.float32)
        metal = np.zeros(count, np.float32)
        suit = tag == "suit"

        # tronco: ombreira areia com vivo coral, laterais areia
        yoke = 1.292 + 0.55 * np.minimum(np.abs(x), 0.09)
        upper = torso & suit & (y > yoke)
        paint(color, upper, SAND)
        paint(color, torso & suit & (np.abs(y - yoke) < 0.0085), CORAL)
        flank = torso & suit & (y < 1.265) & (y > 1.048) & (np.abs(n[:, 0]) > 0.55)
        paint(color, flank & (np.abs(x) > 0.094), TEAL_DARK)
        paint(color, torso & suit & (np.abs(np.abs(x) - 0.094) < 0.0050) & (y < 1.265) & (y > 1.048), CORAL)
        # braços e pernas: listra dupla por fora
        for mask, pairs, out_dir in ((arm, ((shapes.SHOULDER, shapes.ELBOW), (shapes.ELBOW, shapes.WRIST)),
                                      np.array([0.7071, 0.7071, 0.0])),
                                     (leg, ((shapes.HIP, shapes.KNEE), (shapes.KNEE, shapes.ANKLE)),
                                      np.array([1.0, 0.0, 0.0]))):
            best = np.full(count, 9.0, np.float32)
            angle = np.zeros(count, np.float32)
            for a, b in pairs:
                t, radial, d, length, _ = self.limb_coords(p, side, a, b)
                closer = (d < best) & (t > -0.02) & (t < length + 0.02)
                best[closer] = d[closer]
                angle[closer] = (radial @ out_dir)[closer]
            paint(color, mask & suit & (angle > 0.955), CORAL)
            paint(color, mask & suit & (angle > 0.905) & (angle <= 0.935), SAND)
            rough[mask & suit & (angle > 0.955)] = 0.62
        # joelheiras e punhos
        knee = leg & (np.abs(y - 0.505) < 0.055) & (n[:, 2] > 0.55)
        paint(color, knee, TEAL_DARK)
        for s_side in (1.0, -1.0):
            wrist = np.array([shapes.WRIST[0] * s_side, shapes.WRIST[1], shapes.WRIST[2]])
            cuff = arm & (np.linalg.norm(p - wrist, axis=1) < 0.058)
            paint(color, cuff, CHARCOAL)
            paint(color, arm & (np.abs(np.linalg.norm(p - wrist, axis=1) - 0.058) < 0.004), CORAL)

        # decalques: nome nas costas e no peito
        back = torso & suit & (n[:, 2] < -0.25) & (z < 0.0)
        ink = sample_decal(DECAL_BACK, x, y, -0.105, 0.105, 1.135, 1.247, mirror=True) * back
        paint(color, ink, SAND)
        ink = sample_decal(DECAL_CHEST, x, y, 0.028, 0.112, 1.357, 1.385) * (torso & suit & (n[:, 2] > 0.2) & (z > 0))
        paint(color, ink, TEAL)
        wave = torso & suit & (z > 0) & (x > 0.036) & (x < 0.104) & (
            np.abs(y - (1.350 + 0.0028 * np.sin(x * 260))) < 0.0022)
        paint(color, wave, CORAL)

        # zíper
        front = (z > 0.02) & torso & (suit | (tag == "collar")) & (y > 1.05) & (y < 1.462)
        zipper = front & (np.abs(x) < 0.0046)
        paint(color, front & (np.abs(x) < 0.011), CHARCOAL)
        paint(color, zipper, (176, 178, 184))
        metal[zipper] = 1.0
        rough[zipper] = 0.34
        pull = front & (np.abs(x) < 0.007) & (np.abs(y - 1.425) < 0.014)
        paint(color, pull, CORAL)

        collar = tag == "collar"
        paint(color, collar & (np.abs(x) > 0.011), SAND)
        paint(color, collar & (y > 1.453), CORAL)

        belt = tag == "belt"
        paint(color, belt, CHARCOAL)
        rough[belt] = 0.48
        buckle = belt & (z > 0.06) & (np.abs(x) < 0.028) & (np.abs(y - 1.030) < 0.0135)
        paint(color, buckle, (190, 150, 96))
        metal[buckle] = 1.0
        rough[buckle] = 0.32

        glove = tag == "glove"
        paint(color, glove, CHARCOAL)
        rough[glove] = 0.50
        knuckle = glove & (np.abs(y - 0.962) < 0.0085) & (n[:, 0] * side > 0.2)
        paint(color, knuckle, CORAL)
        boot = tag == "boot"
        paint(color, boot, CHARCOAL)
        rough[boot] = 0.45
        paint(color, boot & (np.abs(y - 0.172) < 0.011), CORAL)
        paint(color, boot & (np.abs(y - (0.052 + 0.20 * (0.06 - z))) < 0.006) & (np.abs(n[:, 0]) > 0.5), SAND)
        sole = tag == "sole"
        paint(color, sole, SOLE)
        rough[sole] = 0.86
        paint(color, sole & (y < 0.007), (60, 56, 52))

        # variação de tecido e leve desgaste nas solas e joelhos
        shade = 0.93 + 0.14 * noise3(p, 46.0, 9) + 0.05 * (noise3(p, 520.0, 10) - 0.5)
        color *= shade[:, None]
        rough += (noise3(p, 90.0, 11) - 0.5) * 0.10
        return color, rough, metal


class HeadRules:
    def __init__(self, tags, bones):
        self.tags = np.asarray(tags)

    def height(self, p, idx):
        tag = self.tags[idx]
        h = noise3(p, 1100.0, 21) * 0.000055 + noise3(p, 260.0, 22) * 0.00008
        h += (tag == "lips") * 0.00007 * np.sin(2 * np.pi * p[:, 0] / 0.0026 + 5 * noise3(p, 260.0, 23))
        return h.astype(np.float32)

    def albedo(self, p, n, idx):
        tag = self.tags[idx]
        x, y, z = p[:, 0], p[:, 1], p[:, 2]
        count = len(p)
        color = np.tile(np.array(SKIN, np.float32), (count, 1))
        color *= (0.95 + 0.10 * noise3(p, 75.0, 31))[:, None]
        color *= (0.975 + 0.05 * noise3(p, 520.0, 32))[:, None]
        rough = np.full(count, 0.52, np.float32) + (noise3(p, 190.0, 33) - 0.5) * 0.12
        metal = np.zeros(count, np.float32)

        def blob(cx, cy, cz, r):
            return np.exp(-(((x - cx) ** 2 + (y - cy) ** 2 + (z - cz) ** 2) / (r * r)))

        ax = np.abs(x)
        warm = blob(0.038, 1.583, 0.066, 0.019) + blob(-0.038, 1.583, 0.066, 0.019)
        paint(color, warm * 0.34, (166, 82, 66))
        paint(color, blob(0, 1.580, 0.098, 0.012) * 0.28, (168, 84, 66))
        paint(color, blob(0, 1.540, 0.072, 0.020) * 0.12, (160, 96, 70))
        # sombra suave nas pálpebras e no sulco do nariz
        lid = tag == "lid"
        shadow = np.exp(-(((ax - shapes.EYE_X) / 0.017) ** 2 + ((y - 1.6135) / 0.0075) ** 2)) * (z > 0.05)
        paint(color, shadow * 0.45, (96, 56, 48))
        # sobrancelhas: arco com fios
        brow_y = 1.6305 + 0.0042 * np.sin(np.clip((ax - 0.012) / 0.040, 0, 1) * np.pi) - 0.05 * np.maximum(ax - 0.042, 0)
        thick = 0.0036 * (1.0 - smooth(0.036, 0.054, ax))
        hairs = 0.55 + 0.45 * smooth(0.35, 0.65, noise3(p * np.array([1.0, 3.2, 1.0]), 620.0, 34))
        brow = (1 - smooth(thick * 0.55, thick * 1.35 + 1e-5, np.abs(y - brow_y))) * smooth(0.008, 0.015, ax) * (z > 0.05)
        paint(color, brow * hairs * 0.92, (36, 22, 18))
        # cílios: linha escura na borda da pálpebra superior
        eye_dx = (ax - shapes.EYE_X) / 0.0150
        upper_edge = shapes.EYE_Y + 0.0067 * np.sqrt(np.clip(1 - eye_dx ** 2, 0, 1)) + 0.0006 * eye_dx
        lash = gauss(y - upper_edge, 0.0016) * (np.abs(eye_dx) < 1.05) * (z > 0.06)
        paint(color, lash * 0.95, (24, 15, 13))
        lower_edge = shapes.EYE_Y - 0.0061 * np.sqrt(np.clip(1 - eye_dx ** 2, 0, 1))
        paint(color, gauss(y - lower_edge, 0.0009) * (np.abs(eye_dx) < 1.0) * (z > 0.06) * 0.6, (60, 34, 28))
        lips = tag == "lips"
        paint(color, lips * 0.85, (146, 78, 72))
        paint(color, lips & (y > 1.5528), (126, 68, 62))
        rough[lips] = 0.46
        paint(color, gauss(y - 1.5528, 0.0011) * (ax < 0.018) * (z > 0.06), (76, 36, 34))
        # narinas
        paint(color, blob(0.0075, 1.5715, 0.087, 0.0036) + blob(-0.0075, 1.5715, 0.087, 0.0036), (60, 30, 24))
        # raiz do cabelo
        hairline = smooth(-0.004, 0.006, np.maximum(y - 1.677, 0) - np.maximum(z - 0.045, 0) * 0.55) * (y > 1.677)
        paint(color, hairline * 0.8, (44, 30, 24))
        return color, rough, metal


class EyeRules:
    def __init__(self, *_):
        pass

    def height(self, p, idx):
        return np.zeros(len(p), np.float32)

    def albedo(self, p, n, idx):
        count = len(p)
        cx = np.where(p[:, 0] > 0, shapes.EYE_X, -shapes.EYE_X)
        d = np.stack([p[:, 0] - cx, p[:, 1] - shapes.EYE_Y, p[:, 2] - shapes.EYE_Z], axis=1)
        d /= np.linalg.norm(d, axis=1, keepdims=True)
        gaze = np.stack([-0.045 * np.sign(cx), np.zeros(count), np.ones(count)], axis=1)
        gaze /= np.linalg.norm(gaze, axis=1, keepdims=True)
        angle = np.degrees(np.arccos(np.clip(np.sum(d * gaze, axis=1), -1, 1)))
        color = np.tile(np.array((214, 204, 194), np.float32), (count, 1))
        paint(color, smooth(30, 65, angle), (158, 128, 116))
        iris = angle < 27
        paint(color, iris, (88, 52, 28))
        paint(color, iris * gauss(angle - 16, 5.0) * 0.6, (138, 86, 40))
        paint(color, gauss(angle - 27, 2.4), (30, 18, 14))
        paint(color, angle < 11.5, (10, 6, 5))
        catch = np.degrees(np.arccos(np.clip(d @ (np.array([0.22, 0.26, 0.94]) / 0.9999), -1, 1)))
        paint(color, catch < 4.5, (245, 240, 232))
        rough = np.full(count, 0.12, np.float32)
        return color, rough, np.zeros(count, np.float32)


class HairRules:
    def __init__(self, *_):
        pass

    def height(self, p, idx):
        strands = np.sin(2 * np.pi * (p[:, 1] * 420 + 2.6 * noise3(p, 85.0, 41) + 1.7 * noise3(p, 40.0, 42)))
        return (strands * 0.00030 + noise3(p, 300.0, 43) * 0.00045).astype(np.float32)

    def albedo(self, p, n, idx):
        count = len(p)
        color = np.tile(np.array((34, 23, 19), np.float32), (count, 1))
        streak = noise3(p * np.array([1.0, 0.35, 1.0]), 260.0, 44)
        paint(color, smooth(0.55, 0.85, streak) * 0.65, (78, 50, 34))
        color *= (0.75 + 0.5 * noise3(p, 60.0, 45))[:, None]
        rough = np.full(count, 0.90, np.float32) + (noise3(p, 200.0, 46) - 0.5) * 0.14
        return color, rough, np.zeros(count, np.float32)


class HelmetRules:
    def __init__(self, tags, bones):
        self.tags = np.asarray(tags)

    def height(self, p, idx):
        tag = self.tags[idx]
        return ((tag == "strap") * noise3(p, 500.0, 51) * 0.0003).astype(np.float32)

    def albedo(self, p, n, idx):
        tag = self.tags[idx]
        x, y, z = p[:, 0], p[:, 1], p[:, 2]
        count = len(p)
        color = np.tile(np.array(CORAL, np.float32), (count, 1))
        rough = np.full(count, 0.22, np.float32)
        metal = np.zeros(count, np.float32)
        paint(color, np.abs(x) < 0.026, WHITE)
        paint(color, np.abs(np.abs(x) - 0.033) < 0.0045, TEAL)
        paint(color, np.abs(y - (1.603 - 0.25 * z)) < 0.006, WHITE)
        trim = (y < 1.562 + np.maximum(z, 0) * 0.55) | ((tag == "shell") & (
            np.abs(np.sqrt((x / 0.078) ** 2 + ((y - 1.592) / 0.074) ** 2 + ((z - 0.105) / 0.085) ** 2) - 1.0) < 0.085))
        paint(color, trim, CHARCOAL)
        rough[trim] = 0.6
        strap = tag == "strap"
        paint(color, strap, CHARCOAL)
        rough[strap] = 0.7
        visor = tag == "visor"
        paint(color, visor, (16, 20, 28))
        rough[visor] = 0.06
        metal[visor] = 0.6
        return color, rough, metal


RULES = {"Body": BodyRules, "Head": HeadRules, "Eyes": EyeRules, "Hair": HairRules, "Helmet": HelmetRules}


# ------------------------------------------------------------------ bake

def rasterize(uv, faces, size):
    """Texels cobertos: (índice linear, face, baricêntricas)."""
    pts = uv.astype(np.float64) * size - 0.5
    texels, ids, bary = [], [], []
    for fi, tri in enumerate(faces):
        a, b, c = pts[tri]
        lo = np.maximum(np.floor(np.minimum(np.minimum(a, b), c) - 0.5), 0).astype(int)
        hi = np.minimum(np.ceil(np.maximum(np.maximum(a, b), c) + 0.5), size - 1).astype(int)
        den = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if abs(den) < 1e-12 or hi[0] < lo[0] or hi[1] < lo[1]:
            continue
        xs = np.arange(lo[0], hi[0] + 1)
        ys = np.arange(lo[1], hi[1] + 1)[:, None]
        l0 = ((b[1] - c[1]) * (xs - c[0]) + (c[0] - b[0]) * (ys - c[1])) / den
        l1 = ((c[1] - a[1]) * (xs - c[0]) + (a[0] - c[0]) * (ys - c[1])) / den
        l2 = 1.0 - l0 - l1
        inside = (l0 >= -0.02) & (l1 >= -0.02) & (l2 >= -0.02)
        if not inside.any():
            continue
        row, col = np.nonzero(inside)
        texels.append((lo[1] + row) * size + lo[0] + col)
        ids.append(np.full(len(row), fi, np.int32))
        bary.append(np.stack([l0[inside], l1[inside], l2[inside]], axis=1).astype(np.float32))
    texels, ids, bary = np.concatenate(texels), np.concatenate(ids), np.concatenate(bary)
    texels, first = np.unique(texels, return_index=True)
    return texels, ids[first], bary[first]


def interpolate(values, faces, ids, bary):
    tri = faces[ids]
    return (values[tri[:, 0]] * bary[:, 0:1] + values[tri[:, 1]] * bary[:, 1:2] + values[tri[:, 2]] * bary[:, 2:3])


def normalized(v):
    return v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-12)


def surface_data(mesh, texels_bary):
    """Projeta os pontos da malha leve na superfície exata e acha a primitiva de cada um."""
    ids, bary = texels_bary
    faces = mesh["faces"]
    p = interpolate(mesh["pos"], faces, ids, bary).astype(np.float32)
    n = normalized(interpolate(mesh["nrm"], faces, ids, bary)).astype(np.float32)
    prims = mesh["prims"]
    if prims is None:  # olhos: a própria esfera
        return p, p, n, n, np.zeros(len(p), np.int16)
    q = p.copy()
    for _ in range(2):
        d = sdf.eval_points(prims, q)
        g = sdf.gradient(prims, q)
        q -= g * d[:, None]
    high = sdf.gradient(prims, q)
    bad = (np.linalg.norm(q - p, axis=1) > 0.006) | (np.sum(high * n, axis=1) < 0.25)
    q[bad] = p[bad]
    high[bad] = n[bad]
    return p, q, n, high, sdf.nearest_prim(prims, q)


def bake(meshes):
    albedo = np.zeros((SIZE * SIZE, 3), np.uint8)
    normal = np.zeros((SIZE * SIZE, 3), np.uint8)
    covered = np.zeros(SIZE * SIZE, bool)
    orm_size = SIZE // 2
    orm = np.zeros((orm_size * orm_size, 3), np.uint8)
    orm_covered = np.zeros(orm_size * orm_size, bool)
    chunk = 700_000

    for mesh in meshes:
        prims = mesh["prims"]
        rules = RULES[mesh["name"]]([p.tag for p in prims] if prims else [], [p.bone for p in prims] if prims else [])
        texels, ids, bary = rasterize(mesh["uv"], mesh["faces"], SIZE)
        print(f"  {mesh['name']}: {len(mesh['faces'])} triângulos, {len(texels) / 1e6:.2f} M texels")
        tan_xyz = mesh["tan"][:, :3]
        sign = mesh["tan"][:, 3]
        for start in range(0, len(texels), chunk):
            sel = slice(start, start + chunk)
            tex, fid, b = texels[sel], ids[sel], bary[sel]
            _, q, n, high, idx = surface_data(mesh, (fid, b))
            color, _, _ = rules.albedo(q, high, idx)
            albedo[tex] = np.clip(color + 0.5, 0, 255).astype(np.uint8)
            covered[tex] = True
            # relevo fino -> normal de alta, depois no espaço tangente da malha leve
            eps = 0.00035
            grad = np.zeros_like(q)
            for axis in range(3):
                step = np.zeros(3, np.float32)
                step[axis] = eps
                grad[:, axis] = (rules.height(q + step, idx) - rules.height(q - step, idx)) / (2 * eps)
            grad -= high * np.sum(grad * high, axis=1, keepdims=True)
            detail = normalized(high - grad)
            t = interpolate(tan_xyz, mesh["faces"], fid, b)
            t = normalized(t - n * np.sum(t * n, axis=1, keepdims=True))
            bit = np.cross(n, t) * sign[mesh["faces"][fid][:, 0]][:, None]
            ts = np.stack([np.sum(detail * t, axis=1), np.sum(detail * bit, axis=1), np.sum(detail * n, axis=1)], axis=1)
            ts[:, 2] = np.maximum(ts[:, 2], 0.2)
            ts = normalized(ts)
            normal[tex] = np.clip((ts * 0.5 + 0.5) * 255 + 0.5, 0, 255).astype(np.uint8)

        # ORM em meia resolução: oclusão pelo campo de distância, rugosidade e metal
        texels, ids, bary = rasterize(mesh["uv"], mesh["faces"], orm_size)
        for start in range(0, len(texels), chunk):
            sel = slice(start, start + chunk)
            tex, fid, b = texels[sel], ids[sel], bary[sel]
            _, q, n, high, idx = surface_data(mesh, (fid, b))
            _, rough, metal = rules.albedo(q, high, idx)
            occlusion = np.ones(len(q), np.float32)
            if prims is not None:
                total = np.zeros(len(q), np.float32)
                for i, reach in enumerate((0.006, 0.014, 0.028, 0.055)):
                    d = sdf.eval_points(prims, q + high * reach, margin=0.06)
                    total += np.clip(1.0 - d / reach, 0, 1) * 0.5 ** i
                occlusion = np.clip(1.0 - total * 0.52, 0.18, 1.0)
            else:
                height = (q[:, 1] - shapes.EYE_Y) / shapes.EYE_R
                occlusion = np.clip(1.0 - np.clip(height, 0, 1) * 0.55, 0.3, 1.0)
            orm[tex] = np.clip(np.stack([occlusion, rough, metal], axis=1) * 255 + 0.5, 0, 255).astype(np.uint8)
            orm_covered[tex] = True

    # escurece o albedo onde a oclusão é forte (a luz direta não usa o canal AO)
    return albedo, covered, normal, orm, orm_covered


def dilate(image, covered, size):
    """Preenche as frestas entre as ilhas com o texel coberto mais próximo."""
    img = image.reshape(size, size, -1)
    mask = covered.reshape(size, size)
    _, (rows, cols) = ndimage.distance_transform_edt(~mask, return_indices=True)
    return img[rows, cols]


# ------------------------------------------------------------------ pesos

def body_weights(mesh):
    verts = mesh["pos"].astype(np.float32)
    count = len(verts)
    dist = np.full((count, len(JOINTS)), 9.0, np.float32)
    for prim in mesh["prims"]:
        if prim.sub:
            continue
        near = np.all((verts >= prim.lo - 0.07) & (verts <= prim.hi + 0.07), axis=1)
        if near.any():
            s = verts[near]
            b = BONE[prim.bone]
            dist[near, b] = np.minimum(dist[near, b], prim.fn(s[:, 0], s[:, 1], s[:, 2]))
    nearest = dist.min(axis=1, keepdims=True)
    w = np.exp(-np.maximum(dist - nearest, 0) / 0.014)
    w[dist > nearest + 0.05] = 0
    # o tronco abaixo da axila não segue o braço
    torso = (np.abs(verts[:, 0]) < 0.128) & (verts[:, 1] < 1.29)
    for side in ("Left", "Right"):
        for name in ("Arm", "ForeArm", "Hand"):
            w[torso, BONE[side + name]] = 0
        other = verts[:, 0] * (1 if side == "Left" else -1) < -0.004
        for name in ("Shoulder", "Arm", "ForeArm", "Hand", "UpLeg", "Leg", "Foot", "ToeBase"):
            w[other, BONE[side + name]] = 0
    w /= np.maximum(w.sum(axis=1, keepdims=True), 1e-9)
    # suaviza pela vizinhança da malha (pontos duplicados pelo UV contam como um só)
    _, weld = np.unique(np.round(verts, 5), axis=0, return_inverse=True)
    n = weld.max() + 1
    faces = weld[mesh["faces"]]
    edges = np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]])
    adj = sparse.coo_matrix((np.ones(len(edges)), (edges[:, 0], edges[:, 1])), shape=(n, n)).tocsr()
    adj = adj + adj.T
    adj.data[:] = 1.0
    degree = np.maximum(np.asarray(adj.sum(axis=1)).ravel(), 1)
    welded = np.zeros((n, len(JOINTS)), np.float32)
    welded[weld] = w
    for _ in range(5):
        welded = 0.5 * welded + 0.5 * (adj @ welded) / degree[:, None]
    return top4(welded[weld])


def top4(w):
    order = np.argsort(-w, axis=1)[:, :4]
    value = np.take_along_axis(w, order, axis=1)
    value[value < 0.004] = 0
    value /= np.maximum(value.sum(axis=1, keepdims=True), 1e-9)
    order[value == 0] = 0
    return order.astype(np.uint16), value.astype(np.float32)


def head_weights(mesh, neck_blend):
    verts = mesh["pos"]
    w = np.zeros((len(verts), len(JOINTS)), np.float32)
    if neck_blend:
        head = smooth(1.488, 1.548, verts[:, 1])
        chest = 1.0 - smooth(1.415, 1.455, verts[:, 1])
        w[:, BONE["Head"]] = head
        w[:, BONE["Spine02"]] = chest
        w[:, BONE["neck"]] = np.clip(1.0 - head - chest, 0, 1)
    else:
        w[:, BONE["Head"]] = 1.0
    return top4(w)


# ------------------------------------------------------------------ saída

def export(meshes, path):
    g = GLB()
    material = g.material("nara", color=(1, 1, 1, 1), roughness=0.7)
    root = g.node("Nara")
    positions = {name: pos for name, _, pos in JOINTS}
    nodes = {}
    for name, parent, pos in JOINTS:
        base = positions[parent] if parent else np.zeros(3)
        nodes[name] = g.node(name, translation=pos - base, parent=nodes[parent] if parent else root)
    inverse = np.tile(np.eye(4), (len(JOINTS), 1, 1))
    for i, (_, _, pos) in enumerate(JOINTS):
        inverse[i, :3, 3] = -pos
    skin = g.skin([nodes[name] for name, _, _ in JOINTS], inverse, nodes["Hips"])
    merged = {"Face": ("Head", "Eyes"), "Body": ("Body",), "Hair": ("Hair",), "Helmet": ("Helmet",)}
    by_name = {m["name"]: m for m in meshes}
    for node_name, parts in merged.items():
        prims = []
        for part in parts:
            m = by_name[part]
            if part == "Body":
                joints, weights = body_weights(m)
            else:
                joints, weights = head_weights(m, part == "Head")
            prims.append({"pos": m["pos"], "nrm": m["nrm"], "uv": m["uv"], "tan": m["tan"],
                          "idx": m["faces"].reshape(-1), "joints": joints, "weights": weights, "material": material})
        g.node(node_name, g.mesh(node_name, prims), parent=root, skin=skin)
    g.save(path)


def main():
    print("malhas...")
    meshes = unwrap(build_meshes())
    total = sum(len(m["faces"]) for m in meshes)
    print(f"  {total} triângulos no total")
    print("texturas...")
    albedo, covered, normal, orm, orm_covered = bake(meshes)
    out = ROOT / "assets" / "pilot"
    out.mkdir(parents=True, exist_ok=True)
    Image.fromarray(dilate(albedo, covered, SIZE).astype(np.uint8), "RGB").save(out / "nara_albedo.png", optimize=False)
    Image.fromarray(dilate(normal, covered, SIZE).astype(np.uint8), "RGB").save(out / "nara_normal.png")
    Image.fromarray(dilate(orm, orm_covered, SIZE // 2).astype(np.uint8), "RGB").save(out / "nara_orm.png")
    print("esqueleto e pesos...")
    export(meshes, ROOT / "assets" / "models" / "pilot.glb")
    for p in sorted(out.glob("*.png")) + [ROOT / "assets/models/pilot.glb"]:
        print(f"  {p.relative_to(ROOT)}  {p.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
