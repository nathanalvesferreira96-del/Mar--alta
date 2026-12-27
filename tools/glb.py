"""Escritor mínimo de glTF 2.0 binário (.glb) para os geradores de assets.

Só o que o projeto usa: malhas com várias superfícies, UV/UV2, cor de vértice,
tangentes, pele (juntas e pesos), materiais PBR, texturas embutidas e nós.
"""
from __future__ import annotations

import json
import struct

import numpy as np

_FLOAT, _UBYTE, _USHORT, _UINT = 5126, 5121, 5123, 5125
_ARRAY, _ELEMENT = 34962, 34963
_DTYPE = {_FLOAT: np.float32, _UBYTE: np.uint8, _USHORT: np.uint16, _UINT: np.uint32}
_NCOMP = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


class GLB:
    def __init__(self) -> None:
        self.bin = bytearray()
        self.doc: dict = {
            "asset": {"version": "2.0", "generator": "mare-alta tools/glb.py"},
            "buffers": [], "bufferViews": [], "accessors": [], "meshes": [],
            "materials": [], "nodes": [], "scenes": [{"nodes": []}], "scene": 0,
        }
        self._material_index: dict[str, int] = {}

    # ------------------------------------------------------------------ dados
    def _view(self, data: bytes, target: int | None = None) -> int:
        while len(self.bin) % 4:
            self.bin.append(0)
        view = {"buffer": 0, "byteOffset": len(self.bin), "byteLength": len(data)}
        if target:
            view["target"] = target
        self.bin.extend(data)
        self.doc["bufferViews"].append(view)
        return len(self.doc["bufferViews"]) - 1

    def accessor(self, array: np.ndarray, kind: str, ctype: int = _FLOAT,
                 target: int | None = _ARRAY, minmax: bool = False,
                 normalized: bool = False) -> int:
        arr = np.ascontiguousarray(array, dtype=_DTYPE[ctype])
        if kind != "SCALAR":
            arr = arr.reshape(-1, _NCOMP[kind])
        acc = {"bufferView": self._view(arr.tobytes(), target), "componentType": ctype,
               "count": int(arr.shape[0]), "type": kind}
        if normalized:
            acc["normalized"] = True
        if minmax:
            flat = arr.reshape(arr.shape[0], -1)
            acc["min"] = [float(v) for v in flat.min(axis=0)]
            acc["max"] = [float(v) for v in flat.max(axis=0)]
        self.doc["accessors"].append(acc)
        return len(self.doc["accessors"]) - 1

    # -------------------------------------------------------------- materiais
    def image(self, data: bytes, mime: str, name: str) -> int:
        self.doc.setdefault("images", []).append(
            {"bufferView": self._view(data), "mimeType": mime, "name": name})
        self.doc.setdefault("samplers", [{"magFilter": 9729, "minFilter": 9987,
                                          "wrapS": 10497, "wrapT": 10497}])
        self.doc.setdefault("textures", []).append(
            {"source": len(self.doc["images"]) - 1, "sampler": 0})
        return len(self.doc["textures"]) - 1

    def material(self, name: str, color=(1, 1, 1, 1), metallic=0.0, roughness=0.8,
                 emissive=None, blend=False, mask=False, double_sided=False,
                 base_tex=None, normal_tex=None, orm_tex=None) -> int:
        if name in self._material_index:
            return self._material_index[name]
        pbr = {"baseColorFactor": [float(c) for c in color],
               "metallicFactor": float(metallic), "roughnessFactor": float(roughness)}
        mat: dict = {"name": name, "pbrMetallicRoughness": pbr}
        if base_tex is not None:
            pbr["baseColorTexture"] = {"index": base_tex}
        if orm_tex is not None:
            pbr["metallicRoughnessTexture"] = {"index": orm_tex}
            mat["occlusionTexture"] = {"index": orm_tex}
        if normal_tex is not None:
            mat["normalTexture"] = {"index": normal_tex}
        if emissive is not None:
            mat["emissiveFactor"] = [float(min(1.0, c)) for c in emissive]
        if blend:
            mat["alphaMode"] = "BLEND"
        elif mask:
            mat["alphaMode"] = "MASK"
            mat["alphaCutoff"] = 0.5
        if double_sided:
            mat["doubleSided"] = True
        self.doc["materials"].append(mat)
        self._material_index[name] = len(self.doc["materials"]) - 1
        return self._material_index[name]

    # ----------------------------------------------------------------- malhas
    def mesh(self, name: str, primitives: list[dict]) -> int:
        """Cada primitiva: pos, idx, material e opcionais nrm, uv, uv2, col, tan, joints, weights."""
        prims = []
        for p in primitives:
            pos = np.asarray(p["pos"], np.float32).reshape(-1, 3)
            idx = np.asarray(p["idx"], np.uint32).reshape(-1)
            if len(idx) == 0:
                continue
            nrm = p.get("nrm")
            if nrm is None:
                nrm = vertex_normals(pos, idx)
            attrs = {"POSITION": self.accessor(pos, "VEC3", minmax=True),
                     "NORMAL": self.accessor(nrm, "VEC3")}
            if p.get("uv") is not None:
                attrs["TEXCOORD_0"] = self.accessor(p["uv"], "VEC2")
            if p.get("uv2") is not None:
                attrs["TEXCOORD_1"] = self.accessor(p["uv2"], "VEC2")
            if p.get("col") is not None:
                col = np.clip(np.asarray(p["col"], np.float32), 0, 1)
                attrs["COLOR_0"] = self.accessor(np.round(col * 255), "VEC4", _UBYTE, normalized=True)
            if p.get("tan") is not None:
                attrs["TANGENT"] = self.accessor(p["tan"], "VEC4")
            if p.get("joints") is not None:
                attrs["JOINTS_0"] = self.accessor(p["joints"], "VEC4", _USHORT)
                attrs["WEIGHTS_0"] = self.accessor(p["weights"], "VEC4")
            if len(pos) < 65535:
                ind = self.accessor(idx, "SCALAR", _USHORT, _ELEMENT)
            else:
                ind = self.accessor(idx, "SCALAR", _UINT, _ELEMENT)
            prims.append({"attributes": attrs, "indices": ind, "material": p["material"]})
        self.doc["meshes"].append({"name": name, "primitives": prims})
        return len(self.doc["meshes"]) - 1

    # ------------------------------------------------------------------- nós
    def node(self, name: str, mesh: int | None = None, translation=None, rotation=None,
             parent: int | None = None, skin: int | None = None, extras=None) -> int:
        node: dict = {"name": name}
        if mesh is not None:
            node["mesh"] = mesh
        if translation is not None:
            node["translation"] = [float(v) for v in translation]
        if rotation is not None:
            node["rotation"] = [float(v) for v in rotation]
        if skin is not None:
            node["skin"] = skin
        if extras:
            node["extras"] = extras
        self.doc["nodes"].append(node)
        index = len(self.doc["nodes"]) - 1
        if parent is None:
            self.doc["scenes"][0]["nodes"].append(index)
        else:
            self.doc["nodes"][parent].setdefault("children", []).append(index)
        return index

    def skin(self, joint_nodes: list[int], inverse_bind: np.ndarray, skeleton_root: int) -> int:
        """inverse_bind: (N,4,4) em ordem linha-maior; gravado em coluna-maior."""
        mats = np.ascontiguousarray(np.transpose(inverse_bind, (0, 2, 1)), np.float32)
        acc = self.accessor(mats.reshape(-1, 16), "MAT4", target=None)
        self.doc.setdefault("skins", []).append(
            {"joints": joint_nodes, "inverseBindMatrices": acc, "skeleton": skeleton_root})
        return len(self.doc["skins"]) - 1

    def save(self, path) -> None:
        while len(self.bin) % 4:
            self.bin.append(0)
        self.doc["buffers"] = [{"byteLength": len(self.bin)}]
        doc = {k: v for k, v in self.doc.items() if v != []}
        text = json.dumps(doc, separators=(",", ":")).encode()
        text += b" " * (-len(text) % 4)
        total = 12 + 8 + len(text) + 8 + len(self.bin)
        with open(path, "wb") as f:
            f.write(struct.pack("<III", 0x46546C67, 2, total))
            f.write(struct.pack("<II", len(text), 0x4E4F534A))
            f.write(text)
            f.write(struct.pack("<II", len(self.bin), 0x004E4942))
            f.write(bytes(self.bin))


# ---------------------------------------------------------------- utilidades
def vertex_normals(pos: np.ndarray, idx: np.ndarray) -> np.ndarray:
    tri = idx.reshape(-1, 3)
    a, b, c = pos[tri[:, 0]], pos[tri[:, 1]], pos[tri[:, 2]]
    face = np.cross(b - a, c - a)
    out = np.zeros_like(pos, np.float64)
    for k in range(3):
        np.add.at(out, tri[:, k], face)
    length = np.linalg.norm(out, axis=1, keepdims=True)
    out = np.divide(out, length, out=np.tile([0.0, 1.0, 0.0], (len(pos), 1)), where=length > 1e-12)
    return out.astype(np.float32)


def tangents(pos, nrm, uv, idx) -> np.ndarray:
    """Tangentes por vértice (w com o sinal que casa o +Y do mapa normal glTF)."""
    tri = np.asarray(idx).reshape(-1, 3)
    p0, p1, p2 = pos[tri[:, 0]], pos[tri[:, 1]], pos[tri[:, 2]]
    u0, u1, u2 = uv[tri[:, 0]], uv[tri[:, 1]], uv[tri[:, 2]]
    e1, e2 = p1 - p0, p2 - p0
    d1, d2 = u1 - u0, u2 - u0
    det = d1[:, 0] * d2[:, 1] - d2[:, 0] * d1[:, 1]
    det = np.where(np.abs(det) < 1e-12, 1e-12, det)
    t = (e1 * d2[:, 1:2] - e2 * d1[:, 1:2]) / det[:, None]
    b = (e2 * d1[:, 0:1] - e1 * d2[:, 0:1]) / det[:, None]   # dP/dv
    tan = np.zeros((len(pos), 3))
    bit = np.zeros((len(pos), 3))
    for k in range(3):
        np.add.at(tan, tri[:, k], t)
        np.add.at(bit, tri[:, k], b)
    n = nrm.astype(np.float64)
    tan -= n * np.sum(n * tan, axis=1, keepdims=True)
    length = np.linalg.norm(tan, axis=1, keepdims=True)
    fallback = np.cross(n, [0.0, 0.0, 1.0])
    bad = (length < 1e-9).ravel()
    tan[bad] = fallback[bad] + [1e-6, 0, 0]
    tan /= np.linalg.norm(tan, axis=1, keepdims=True)
    # +Y do mapa normal aponta para "cima" na imagem, isto é, -dP/dv
    w = np.where(np.sum(np.cross(n, tan) * -bit, axis=1) < 0.0, -1.0, 1.0)
    return np.concatenate([tan, w[:, None]], axis=1).astype(np.float32)


class MeshBuilder:
    """Acumula vértices/triângulos de uma superfície."""

    def __init__(self) -> None:
        self.pos, self.uv, self.uv2, self.col, self.idx, self.nrm = [], [], [], [], [], []
        self.count = 0

    def add(self, pos, idx, uv=None, uv2=None, col=None, nrm=None) -> None:
        pos = np.asarray(pos, np.float32).reshape(-1, 3)
        n = len(pos)
        self.pos.append(pos)
        self.idx.append(np.asarray(idx, np.int64).reshape(-1) + self.count)
        self.uv.append(np.zeros((n, 2), np.float32) if uv is None else np.asarray(uv, np.float32).reshape(n, 2))
        self.uv2.append(None if uv2 is None else np.asarray(uv2, np.float32).reshape(n, 2))
        self.col.append(None if col is None else np.asarray(col, np.float32).reshape(n, 4))
        self.nrm.append(None if nrm is None else np.asarray(nrm, np.float32).reshape(n, 3))
        self.count += n

    def primitive(self, material: int, with_tangents: bool = False, flat_normals: bool = False) -> dict:
        pos = np.concatenate(self.pos) if self.pos else np.zeros((0, 3), np.float32)
        idx = np.concatenate(self.idx) if self.idx else np.zeros(0, np.int64)
        uv = np.concatenate(self.uv) if self.uv else np.zeros((0, 2), np.float32)
        p: dict = {"pos": pos, "idx": idx, "uv": uv, "material": material}
        if len(idx) == 0:
            return p
        if any(u is not None for u in self.uv2):
            p["uv2"] = np.concatenate([u if u is not None else np.zeros((len(q), 2), np.float32)
                                       for u, q in zip(self.uv2, self.pos)])
        if any(c is not None for c in self.col):
            p["col"] = np.concatenate([c if c is not None else np.ones((len(q), 4), np.float32)
                                       for c, q in zip(self.col, self.pos)])
        if flat_normals:
            pos, idx, uv = pos[idx], np.arange(len(idx)), uv[idx]
            for key in ("uv2", "col"):
                if key in p:
                    p[key] = p[key][p["idx"]]
            p.update(pos=pos, idx=idx, uv=uv)
            p["nrm"] = vertex_normals(pos, idx)
        elif any(x is not None for x in self.nrm):
            calc = vertex_normals(pos, idx)
            start = 0
            for given, q in zip(self.nrm, self.pos):
                if given is not None:
                    calc[start:start + len(q)] = given
                start += len(q)
            p["nrm"] = calc
        else:
            p["nrm"] = vertex_normals(pos, idx)
        if with_tangents:
            p["tan"] = tangents(p["pos"], p["nrm"], p["uv"], p["idx"])
        return p


def grid_indices(rows: int, cols: int, flip: bool = False, close_cols: bool = False) -> np.ndarray:
    """Índices de uma grade rows x cols de vértices (linha por linha)."""
    out = []
    ncols = cols if close_cols else cols - 1
    for r in range(rows - 1):
        for c in range(ncols):
            a = r * cols + c
            b = r * cols + (c + 1) % cols
            d = (r + 1) * cols + c
            e = (r + 1) * cols + (c + 1) % cols
            quad = [a, d, b, b, d, e]
            if flip:
                quad = [a, b, d, b, e, d]
            out.extend(quad)
    return np.asarray(out, np.int64)
