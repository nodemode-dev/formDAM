import base64
import json
import logging
import math
import os
import re
import struct
import zipfile
from itertools import islice
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw

from . import cards, zipsafe
from .assetkinds import Extract

logger = logging.getLogger(__name__)

MAX_READ = 512 * 1024 * 1024
RENDER_TRIS = 40_000
VIEWER_TRIS = 12_000
MAX_POINTS = 200_000
MAX_VERTS = 2_000_000
MAX_FACES = 4_000_000
MAX_COUNT = 5_000_000
REQUEST_READ = 64 * 1024 * 1024
MAX_FACE_VERTS = 4096
STL_VERTEX = re.compile(r"vertex\s+([-+0-9.eE]+)\s+([-+0-9.eE]+)\s+([-+0-9.eE]+)")
MAX_PRIMITIVES = 4096
MAX_MESHES = 4096
BACKGROUND = (30, 28, 24)
SURFACE = np.array([214, 204, 186], dtype=np.float32)
LIGHT = np.array([0.35, 0.55, 0.76], dtype=np.float32)
GLB_MAGIC = b"glTF"
COMPONENTS = {5120: "b", 5121: "B", 5122: "h", 5123: "H", 5125: "I", 5126: "f"}
WIDTHS = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}
STEP_POINT = re.compile(rb"CARTESIAN_POINT\s*\(\s*'[^']*'\s*,\s*\(\s*([-+0-9.Ee]+)\s*,\s*([-+0-9.Ee]+)\s*,\s*([-+0-9.Ee]+)\s*\)")
STEP_HEADER = re.compile(rb"(FILE_DESCRIPTION|FILE_NAME|FILE_SCHEMA)\s*\((.*?)\)\s*;", re.DOTALL)
STEP_COUNTED = (b"ADVANCED_FACE", b"MANIFOLD_SOLID_BREP", b"PRODUCT(", b"SHELL_BASED_SURFACE_MODEL")
STEP_UNIT = re.compile(rb"SI_UNIT\s*\(\s*\.(MILLI|CENTI|KILO)?\.?\s*,?\s*\.METRE\.")
USDA_POINTS = re.compile(r"point3f\[\]\s+points\s*=\s*\[(.*?)\]", re.DOTALL)
USDA_COUNTS = re.compile(r"int\[\]\s+faceVertexCounts\s*=\s*\[(.*?)\]", re.DOTALL)
USDA_INDICES = re.compile(r"int\[\]\s+faceVertexIndices\s*=\s*\[(.*?)\]", re.DOTALL)
USD_MATERIAL = re.compile(r'def\s+Material\s+"([^"]+)"')
TUPLE = re.compile(r"\(\s*([-+0-9.eE]+)\s*,\s*([-+0-9.eE]+)\s*,\s*([-+0-9.eE]+)\s*\)")


class ModelError(ValueError):
    pass


@dataclass(frozen=True)
class Mesh:
    vertices: np.ndarray
    faces: np.ndarray
    meta: Dict[str, Any] = field(default_factory=dict)
    points_only: bool = False


def _read(path: str) -> bytes:
    if os.path.getsize(path) > MAX_READ:
        raise ModelError("This model is too large to preview")
    with open(path, "rb") as handle:
        return handle.read()


def _fan(polygon: List[int]) -> List[Tuple[int, int, int]]:
    return [(polygon[0], polygon[i], polygon[i + 1]) for i in range(1, len(polygon) - 1)]


def read_stl(data: bytes) -> Mesh:
    if len(data) >= 84:
        count = struct.unpack_from("<I", data, 80)[0]
        if 84 + count * 50 == len(data):
            if count > MAX_FACES:
                raise ModelError("This STL file has more triangles than formDAM previews")
            rec = np.frombuffer(data, dtype=np.dtype([("n", "<3f4"), ("v", "<9f4"), ("a", "<u2")]), count=count, offset=84)
            verts = rec["v"].reshape(-1, 3).astype(np.float32)
            return Mesh(verts, np.arange(len(verts), dtype=np.int64).reshape(-1, 3), {"format": "STL (binary)"})
    text = data.decode("latin-1")
    found = [m.groups() for m in islice(STL_VERTEX.finditer(text), MAX_VERTS + 1)]
    if len(found) > MAX_VERTS:
        raise ModelError("This STL file has more triangles than formDAM previews")
    if not found or len(found) % 3:
        raise ModelError("No triangles in this STL file")
    verts = np.array(found, dtype=np.float32)
    return Mesh(verts, np.arange(len(verts), dtype=np.int64).reshape(-1, 3), {"format": "STL (text)"})


def read_obj(data: bytes) -> Mesh:
    verts: List[Tuple[float, float, float]] = []
    faces: List[Tuple[int, int, int]] = []
    materials, groups = set(), set()
    for raw in data.decode("utf-8", "replace").splitlines():
        parts = raw.split()
        if not parts:
            continue
        if len(verts) > MAX_VERTS or len(faces) > MAX_FACES:
            raise ModelError("This model has too many vertices or faces to preview")
        if parts[0] == "v" and len(parts) >= 4:
            verts.append((float(parts[1]), float(parts[2]), float(parts[3])))
        elif parts[0] == "f" and len(parts) >= 4:
            if len(parts) - 1 > MAX_FACE_VERTS or len(faces) + len(parts) - 3 > MAX_FACES:
                raise ModelError("This model has too many faces to preview")
            idx = []
            for token in parts[1:]:
                n = int(token.split("/")[0])
                idx.append(n - 1 if n > 0 else len(verts) + n)
            faces.extend(_fan(idx))
        elif parts[0] == "usemtl" and len(parts) > 1:
            materials.add(parts[1])
        elif parts[0] in ("o", "g") and len(parts) > 1:
            groups.add(parts[1])
    if not verts:
        raise ModelError("No vertices in this OBJ file")
    return Mesh(np.array(verts, dtype=np.float32), np.array(faces or [(0, 0, 0)], dtype=np.int64),
                {"format": "OBJ", "materials": sorted(materials)[:50], "objects": len(groups) or None})


PLY_TYPES = {"char": "i1", "uchar": "u1", "short": "i2", "ushort": "u2", "int": "i4", "uint": "u4", "float": "f4", "double": "f8",
             "int8": "i1", "uint8": "u1", "int16": "i2", "uint16": "u2", "int32": "i4", "uint32": "u4", "float32": "f4", "float64": "f8"}


def _ply_header(data: bytes) -> Tuple[str, List[Tuple[str, int, List[List[str]]]], int]:
    end = data.find(b"end_header")
    if not data.startswith(b"ply") or end < 0:
        raise ModelError("Not a PLY file")
    body = data.index(b"\n", end) + 1
    fmt, elements = "", []
    for line in data[:end].decode("ascii", "replace").splitlines():
        parts = line.split()
        if not parts:
            continue
        if parts[0] == "format":
            fmt = parts[1]
        elif parts[0] == "element":
            count = int(parts[2])
            if not 0 <= count <= MAX_FACES:
                raise ModelError("This PLY file is larger than formDAM previews")
            elements.append((parts[1], count, []))
        elif parts[0] == "property" and elements:
            elements[-1][2].append(parts[1:])
    return fmt, elements, body


def read_ply(data: bytes) -> Mesh:
    fmt, elements, pos = _ply_header(data)
    verts, faces = None, []
    if fmt == "ascii":
        lines = data[pos:].decode("ascii", "replace").split("\n")
        at = 0
        for name, count, props in elements:
            rows = [ln.split() for ln in lines[at:at + count]]
            at += count
            if name == "vertex":
                if count > MAX_VERTS:
                    raise ModelError("This PLY file is larger than formDAM previews")
                keys = [p[-1] for p in props]
                cols = [keys.index(k) for k in ("x", "y", "z")]
                verts = np.array([[float(r[c]) for c in cols] for r in rows if len(r) >= 3], dtype=np.float32)
            elif name == "face":
                for r in rows:
                    n = int(r[0]) if r else 0
                    if not 0 <= n <= MAX_FACE_VERTS or len(faces) + n > MAX_FACES:
                        raise ModelError("This PLY file is larger than formDAM previews")
                    faces.extend(_fan([int(v) for v in r[1:1 + n]]))
    else:
        order = "<" if fmt == "binary_little_endian" else ">"
        for name, count, props in elements:
            if all(p[0] != "list" for p in props):
                dtype = np.dtype([(p[-1], order + PLY_TYPES[p[0]]) for p in props])
                block = np.frombuffer(data, dtype=dtype, count=count, offset=pos)
                pos += dtype.itemsize * count
                if name == "vertex":
                    if count > MAX_VERTS:
                        raise ModelError("This PLY file is larger than formDAM previews")
                    verts = np.stack([block["x"], block["y"], block["z"]], axis=1).astype(np.float32)
                continue
            if name != "face" or len(props) != 1:
                raise ModelError("This PLY layout is not supported for preview")
            count_t, index_t = order + PLY_TYPES[props[0][1]], order + PLY_TYPES[props[0][2]]
            csize, isize = np.dtype(count_t).itemsize, np.dtype(index_t).itemsize
            for _ in range(count):
                n = int(np.frombuffer(data, dtype=count_t, count=1, offset=pos)[0])
                if not 0 <= n <= MAX_FACE_VERTS or pos + csize + n * isize > len(data) or len(faces) + n > MAX_FACES:
                    raise ModelError("This PLY file is larger than formDAM previews or ends early")
                idx = np.frombuffer(data, dtype=index_t, count=n, offset=pos + csize).tolist()
                pos += csize + n * isize
                faces.extend(_fan(idx))
    if verts is None or not len(verts):
        raise ModelError("No vertices in this PLY file")
    return Mesh(verts, np.array(faces, dtype=np.int64) if faces else np.zeros((0, 3), dtype=np.int64),
                {"format": f"PLY ({fmt.replace('_', ' ')})"}, points_only=not faces)


def _gltf_parts(data: bytes) -> Tuple[Dict[str, Any], Optional[bytes]]:
    if data[:4] == GLB_MAGIC:
        length = struct.unpack_from("<I", data, 8)[0]
        pos, doc, binary = 12, None, None
        while pos + 8 <= min(length, len(data)):
            size, kind = struct.unpack_from("<II", data, pos)
            chunk = data[pos + 8:pos + 8 + size]
            if kind == 0x4E4F534A:
                doc = json.loads(chunk)
            elif kind == 0x004E4942:
                binary = chunk
            pos += 8 + size
        if doc is None:
            raise ModelError("This GLB has no JSON chunk")
        return doc, binary
    return json.loads(data), None


def _buffer(doc: Dict[str, Any], index: int, binary: Optional[bytes]) -> bytes:
    buf = doc["buffers"][index]
    uri = buf.get("uri")
    if uri is None:
        if binary is None:
            raise ModelError("A buffer is missing")
        return binary
    if uri.startswith("data:") and "," in uri:
        return base64.b64decode(uri.split(",", 1)[1])
    raise ModelError("This glTF keeps its geometry in a separate file")


def _accessor(doc: Dict[str, Any], index: int, binary: Optional[bytes]) -> np.ndarray:
    acc = doc["accessors"][index]
    view = doc["bufferViews"][acc["bufferView"]]
    data = _buffer(doc, view["buffer"], binary)
    width = WIDTHS[acc["type"]]
    dtype = np.dtype("<" + COMPONENTS[acc["componentType"]])
    element = dtype.itemsize * width
    offset = int(view.get("byteOffset", 0)) + int(acc.get("byteOffset", 0))
    stride = int(view.get("byteStride") or element)
    count = int(acc["count"])
    if not 1 <= count <= MAX_COUNT:
        raise ModelError("An accessor count is out of range")
    if stride < element or stride > 252 or (stride != element and stride % 4):
        raise ModelError("An accessor stride is invalid")
    if offset < 0 or offset + stride * (count - 1) + element > len(data):
        raise ModelError("An accessor runs past its buffer")
    if stride == element:
        return np.frombuffer(data, dtype=dtype, count=count * width, offset=offset).reshape(count, width)
    raw = np.frombuffer(data, dtype=np.uint8, count=stride * (count - 1) + element, offset=offset)
    rows = np.lib.stride_tricks.as_strided(raw, shape=(count, element), strides=(stride, 1))
    return np.ascontiguousarray(rows).view(dtype).reshape(count, width)


def gltf_facts(doc: Dict[str, Any]) -> Dict[str, Any]:
    tris, lo, hi = 0, None, None
    for mesh in doc.get("meshes") or []:
        for prim in mesh.get("primitives") or []:
            acc = (doc.get("accessors") or [])[prim.get("attributes", {}).get("POSITION", -1)] if "POSITION" in prim.get("attributes", {}) else None
            if acc and acc.get("min") and acc.get("max"):
                lo = np.minimum(lo, acc["min"]) if lo is not None else np.array(acc["min"], dtype=float)
                hi = np.maximum(hi, acc["max"]) if hi is not None else np.array(acc["max"], dtype=float)
            if prim.get("mode", 4) == 4:
                count = (doc["accessors"][prim["indices"]]["count"] if "indices" in prim else (acc or {}).get("count", 0))
                tris += count // 3
    facts = {"meshes": len(doc.get("meshes") or []), "materials": [m.get("name") or f"Material {i + 1}" for i, m in enumerate(doc.get("materials") or [])][:50],
             "generator": str((doc.get("asset") or {}).get("generator") or "")[:120], "triangles": tris, "units": "m"}
    if lo is not None:
        facts["size"] = [round(float(v), 6) for v in (hi - lo)]
    return facts


def read_gltf(data: bytes) -> Mesh:
    doc, binary = _gltf_parts(data)
    facts = {"format": "GLB" if data[:4] == GLB_MAGIC else "glTF", **gltf_facts(doc)}
    verts, faces, base, indices, prims = [], [], 0, 0, 0
    meshes = doc.get("meshes") or []
    if len(meshes) > MAX_MESHES:
        raise ModelError("This model has too many meshes to preview")
    for mesh in meshes:
        for prim in mesh.get("primitives") or []:
            prims += 1
            if prims > MAX_PRIMITIVES:
                raise ModelError("This model has too many primitives to preview")
            if prim.get("mode", 4) != 4 or "POSITION" not in prim.get("attributes", {}):
                continue
            accessors = doc.get("accessors") or []
            count = int(accessors[prim["attributes"]["POSITION"]].get("count", 0))
            index_count = int(accessors[prim["indices"]].get("count", 0)) if "indices" in prim else count
            if base + count > MAX_VERTS or indices + index_count > MAX_FACES * 3:
                raise ModelError("This model has too many vertices or faces to preview")
            pos = _accessor(doc, prim["attributes"]["POSITION"], binary).astype(np.float32)
            idx = (_accessor(doc, prim["indices"], binary).reshape(-1).astype(np.int64) if "indices" in prim
                   else np.arange(len(pos), dtype=np.int64))
            indices += len(idx)
            verts.append(pos)
            faces.append(idx[: len(idx) - len(idx) % 3].reshape(-1, 3) + base)
            base += len(pos)
    if not verts:
        return Mesh(np.zeros((0, 3), np.float32), np.zeros((0, 3), np.int64), facts)
    return Mesh(np.concatenate(verts), np.concatenate(faces), facts)


def _usda(text: str) -> Mesh:
    verts, faces, base = [], [], 0
    for points, counts, indices in zip(USDA_POINTS.findall(text), USDA_COUNTS.findall(text), USDA_INDICES.findall(text)):
        pts = [tuple(float(v) for v in m.groups()) for m in islice(TUPLE.finditer(points), MAX_VERTS + 1)]
        if len(pts) > MAX_VERTS or len(verts) + len(pts) > MAX_VERTS or len(faces) > MAX_FACES:
            raise ModelError("This model has too many points to preview")
        sizes = [int(m.group(0)) for m in islice(re.finditer(r"-?\d+", counts), MAX_FACES + 1)]
        idx = [int(m.group(0)) for m in islice(re.finditer(r"-?\d+", indices), MAX_FACES * 3 + 1)]
        if len(sizes) > MAX_FACES or len(idx) > MAX_FACES * 3:
            raise ModelError("This model has too many faces to preview")
        at = 0
        for n in sizes:
            if n < 3 or n > MAX_FACE_VERTS or len(faces) + n - 2 > MAX_FACES:
                if n < 3:
                    at += max(n, 0)
                    continue
                raise ModelError("This model has too many faces to preview")
            faces.extend(tuple(i + base for i in tri) for tri in _fan(idx[at:at + n]))
            at += n
        verts.extend(pts)
        base += len(pts)
    meta = {"format": "USD (text)", "meshes": len(USDA_POINTS.findall(text)), "materials": sorted(set(USD_MATERIAL.findall(text)))[:50]}
    if not verts:
        raise ModelError("No mesh points in this USD file")
    return Mesh(np.array(verts, dtype=np.float32), np.array(faces or [(0, 0, 0)], dtype=np.int64), meta)


def read_usd(data: bytes, ext: str) -> Mesh:
    if data[:8] == b"PXR-USDC":
        raise ModelError("Binary USD (crate) files are catalogued without a preview")
    if ext == "usdz" or data[:2] == b"PK":
        import io

        budget = zipsafe.Budget(total_cap=MAX_READ)
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            for info in zipsafe.members(archive, budget):
                if info.filename.lower().endswith(".usda"):
                    return _usda(zipsafe.read_member(archive, info, budget).decode("utf-8", "replace"))
        raise ModelError("This USDZ holds only binary USD, catalogued without a preview")
    return _usda(data.decode("utf-8", "replace"))


def read_step(data: bytes) -> Mesh:
    if b"ISO-10303-21" not in data[:200]:
        raise ModelError("Not a STEP file")
    head = {key.decode(): value.decode("latin-1", "replace").strip()[:300] for key, value in STEP_HEADER.findall(data[:20000])}
    found = [m.groups() for m in islice(STEP_POINT.finditer(data), MAX_POINTS + 1)]
    if len(found) > MAX_POINTS:
        raise ModelError("This STEP file has too many points to preview")
    points = np.array([[float(x), float(y), float(z)] for x, y, z in found], dtype=np.float32)
    unit = STEP_UNIT.search(data)
    meta = {"format": "STEP", "schema": head.get("FILE_SCHEMA", "").strip("()' "),
            "faces": data.count(b"ADVANCED_FACE"), "solids": data.count(b"MANIFOLD_SOLID_BREP"),
            "units": {b"MILLI": "mm", b"CENTI": "cm", b"KILO": "km"}.get(unit.group(1), "m") if unit else ""}
    return Mesh(points.reshape(-1, 3), np.zeros((0, 3), np.int64), meta, points_only=True)


def read_iges(data: bytes) -> Mesh:
    lines = data.decode("latin-1", "replace").splitlines()
    sections = [ln[72] if len(ln) > 72 else "" for ln in lines]
    if "G" not in sections:
        raise ModelError("Not an IGES file")
    entries = [ln for ln, sec in zip(lines, sections) if sec == "D"][::2]
    kinds: Dict[int, int] = {}
    for entry in entries:
        try:
            kinds[int(entry[:8])] = kinds.get(int(entry[:8]), 0) + 1
        except ValueError:
            continue
    points = []
    for ln, sec in zip(lines, sections):
        if len(points) > MAX_POINTS:
            raise ModelError("This IGES file has too many points to preview")
        if sec == "P" and ln.startswith("116,"):
            bits = ln[:64].replace(";", ",").split(",")
            try:
                points.append([float(bits[1]), float(bits[2]), float(bits[3])])
            except (ValueError, IndexError):
                continue
    meta = {"format": "IGES", "entities": len(entries), "surfaces": sum(v for k, v in kinds.items() if k in (128, 143, 144, 186))}
    return Mesh(np.array(points, dtype=np.float32).reshape(-1, 3), np.zeros((0, 3), np.int64), meta, points_only=True)


def read_fbx(data: bytes) -> Mesh:
    if data.startswith(b"Kaydara FBX Binary"):
        version = struct.unpack_from("<I", data, 23)[0]
        meta = {"format": f"FBX (binary {version / 1000:.1f})", "geometries": data.count(b"Geometry\x00\x01Mesh")}
    elif b"FBXHeaderExtension" in data[:4096]:
        meta = {"format": "FBX (text)", "geometries": data.count(b'Geometry: ')}
    else:
        raise ModelError("Not an FBX file")
    raise ModelError(json.dumps(meta))


def read_alembic(data: bytes) -> Mesh:
    if data[:5] == b"Ogawa":
        raise ModelError(json.dumps({"format": "Alembic (Ogawa)"}))
    raise ModelError(json.dumps({"format": "Alembic (HDF5)" if data[:8] == b"\x89HDF\r\n\x1a\n" else "Alembic"}))


READERS = {
    "stl": lambda d, e: read_stl(d), "obj": lambda d, e: read_obj(d), "ply": lambda d, e: read_ply(d),
    "glb": lambda d, e: read_gltf(d), "gltf": lambda d, e: read_gltf(d), "usd": read_usd, "usda": read_usd,
    "usdc": read_usd, "usdz": read_usd, "step": lambda d, e: read_step(d), "stp": lambda d, e: read_step(d),
    "iges": lambda d, e: read_iges(d), "igs": lambda d, e: read_iges(d), "fbx": lambda d, e: read_fbx(d),
    "abc": lambda d, e: read_alembic(d),
}


def _view(vertices: np.ndarray, yaw: float = 0.62, pitch: float = 0.42) -> np.ndarray:
    cy, sy, cp, sp = math.cos(yaw), math.sin(yaw), math.cos(pitch), math.sin(pitch)
    turn = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]], dtype=np.float32)
    tilt = np.array([[1, 0, 0], [0, cp, -sp], [0, sp, cp]], dtype=np.float32)
    centre = (vertices.min(axis=0) + vertices.max(axis=0)) / 2
    return (vertices - centre) @ turn.T @ tilt.T


def _fit(view: np.ndarray, width: int, height: int) -> Tuple[np.ndarray, float]:
    span = float(max(np.ptp(view[:, 0]), np.ptp(view[:, 1]), 1e-9))
    scale = min(width, height) * 0.82 / span
    xy = np.stack([width / 2 + view[:, 0] * scale, height / 2 - view[:, 1] * scale], axis=1)
    return xy, scale


def render(mesh: Mesh, size: int = 1024) -> Optional[Image.Image]:
    if not len(mesh.vertices):
        return None
    width, height = size, int(size * 0.75)
    canvas = Image.new("RGB", (width, height), BACKGROUND)
    draw = ImageDraw.Draw(canvas)
    view = _view(mesh.vertices.astype(np.float32))
    xy, _scale = _fit(view, width, height)
    faces = mesh.faces
    if mesh.points_only or not len(faces):
        step = max(1, len(xy) // MAX_POINTS)
        for x, y in xy[::step]:
            draw.point((float(x), float(y)), fill=tuple(int(c) for c in SURFACE))
        return canvas
    faces = faces[(faces < len(view)).all(axis=1) & (faces >= 0).all(axis=1)]
    if len(faces) > RENDER_TRIS:
        faces = faces[:: math.ceil(len(faces) / RENDER_TRIS)]
    tri = view[faces]
    normals = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    lengths = np.linalg.norm(normals, axis=1, keepdims=True)
    normals = normals / np.where(lengths == 0, 1, lengths)
    shade = 0.28 + 0.72 * np.abs(normals @ LIGHT)
    order = np.argsort(tri[:, :, 2].mean(axis=1))
    for i in order:
        colour = tuple(int(c) for c in SURFACE * shade[i])
        pts = [tuple(map(float, xy[j])) for j in faces[i]]
        draw.polygon(pts, fill=colour)
    return canvas


def viewer_mesh(mesh: Mesh) -> Dict[str, Any]:
    faces = mesh.faces
    if len(faces) > VIEWER_TRIS:
        faces = faces[:: math.ceil(len(faces) / VIEWER_TRIS)]
    used, remap = np.unique(faces.reshape(-1), return_inverse=True) if len(faces) else (np.arange(0), np.arange(0))
    verts = mesh.vertices[used] if len(used) else mesh.vertices[:: max(1, len(mesh.vertices) // 20000)]
    centre = (verts.min(axis=0) + verts.max(axis=0)) / 2 if len(verts) else np.zeros(3)
    span = float(np.ptp(verts, axis=0).max()) if len(verts) else 1.0
    norm = np.round((verts - centre) / (span or 1.0), 4)
    return {"positions": norm.reshape(-1).tolist(), "indices": remap.reshape(-1).tolist() if len(faces) else [],
            "points": bool(mesh.points_only or not len(faces))}


def mesh_from_bytes(data: bytes, ext: str) -> Optional[Dict[str, Any]]:
    reader = READERS.get(ext)
    if reader is None or len(data) > REQUEST_READ:
        return None
    try:
        mesh = reader(data, ext)
    except (ModelError, ValueError, KeyError, IndexError, struct.error, zipfile.BadZipFile, zipsafe.ArchiveTooLarge):
        return None
    return viewer_mesh(mesh) if len(mesh.vertices) else None


def extract(path: str, row: Dict[str, Any]) -> Extract:
    ext = (row.get("subkind") or os.path.splitext(path)[1].lstrip(".")).lower()
    reader = READERS.get(ext)
    try:
        mesh = reader(_read(path), ext) if reader else None
    except (ModelError, ValueError, KeyError, IndexError, struct.error, zipfile.BadZipFile, zipsafe.ArchiveTooLarge) as exc:
        text = str(exc)
        try:
            meta = json.loads(text) if text.startswith("{") else {"format": ext.upper(), "note": text}
        except ValueError:
            meta = {"format": ext.upper(), "note": text}
        return Extract(meta=meta, preview=cards.kind_card(ext, [row.get("name") or "", meta.get("format", "")], ext))
    if mesh is None:
        return Extract(meta={"error": "No reader for this model type"})
    verts = mesh.vertices
    meta = dict(mesh.meta)
    if len(verts):
        meta.setdefault("size", [round(float(v), 6) for v in np.ptp(verts, axis=0)])
    if not mesh.points_only:
        meta.setdefault("triangles", int(len(mesh.faces)))
        meta["vertices"] = int(len(verts))
    else:
        meta["points"] = int(len(verts))
    preview = render(mesh) or cards.kind_card(ext, [row.get("name") or ""], ext)
    return Extract(meta=meta, preview=preview, extras={"mesh": viewer_mesh(mesh)} if len(verts) else {})
