"""Turns blended simple shapes (a safe JSON list) into one closed organic mesh."""

from __future__ import annotations

import manifold3d
import numpy as np
import trimesh

from ..contracts.agent_messages import Blob, OrganicShape
from ..contracts.scene_plan import Size
from .meshes import centred, to_manifold, to_trimesh

GRID = 72
MOST_OF_IT = 0.5


def _turn(degrees: list[float]) -> np.ndarray:
    a, b, c = (float(v) for v in np.radians(degrees))
    return trimesh.transformations.euler_matrix(a, b, c, "sxyz")[:3, :3]


def _ellipsoid(p: np.ndarray, blob: Blob) -> np.ndarray:
    if blob.center is None or blob.radii is None:
        raise ValueError(f"ellipsoid '{blob.part}' needs center and radii")
    radii = np.maximum(np.abs(np.array(blob.radii, dtype=float)), 0.3)
    local = p - np.array(blob.center, dtype=float)
    if blob.rotation_deg and any(blob.rotation_deg):
        turn = _turn(blob.rotation_deg)
        local = local @ turn
    k0 = np.linalg.norm(local / radii, axis=-1)
    k1 = np.linalg.norm(local / radii**2, axis=-1)
    return np.where(k1 > 1e-9, k0 * (k0 - 1) / np.maximum(k1, 1e-9), -radii.min())


def _capsule(p: np.ndarray, blob: Blob) -> np.ndarray:
    if blob.start is None or blob.end is None or not blob.start_radius:
        raise ValueError(f"capsule '{blob.part}' needs start, end and start_radius")
    a, b = np.array(blob.start, dtype=float), np.array(blob.end, dtype=float)
    r1 = max(blob.start_radius, 0.3)
    r2 = max(blob.end_radius if blob.end_radius else r1, 0.3)
    line = b - a
    t = np.clip(((p - a) @ line) / max(float(line @ line), 1e-9), 0, 1)
    return np.linalg.norm(p - (a + t[..., None] * line), axis=-1) - (r1 + (r2 - r1) * t)


def _bounds(blob: Blob) -> tuple[np.ndarray, np.ndarray]:
    if blob.shape == "ellipsoid":
        c, r = np.array(blob.center or [0, 0, 0], float), max(np.abs(blob.radii or [1]))
        return c - r, c + r
    a, b = np.array(blob.start or [0, 0, 0], float), np.array(blob.end or [0, 0, 0], float)
    r = max(blob.start_radius or 1, blob.end_radius or 0)
    return np.minimum(a, b) - r, np.maximum(a, b) + r


def build_organic(shape: OrganicShape, size: Size, stated_axes: list[str]) -> trimesh.Trimesh:
    """Blends the shapes, keeps the main body, gives it a flat foot and scales it to size."""
    added = [b for b in shape.blobs if b.operation == "add"]
    if not added:
        raise ValueError("at least one shape must be added")
    lows, highs = zip(*(_bounds(b) for b in added), strict=True)
    low, high = np.min(lows, axis=0) - shape.blend_mm - 1, np.max(highs, axis=0) + shape.blend_mm + 1
    span = high - low
    if span.max() > 2000:
        raise ValueError("shape is far too large")
    step = float(span.max() / GRID)
    counts = np.ceil(span / step).astype(int) + 1
    axes = [low[i] + step * np.arange(counts[i]) for i in range(3)]
    points = np.stack(np.meshgrid(*axes, indexing="ij"), axis=-1)

    # The blend is limited by the thinnest shape, so ears and tails do not melt away.
    field: np.ndarray | None = None
    for blob in added:
        d = _ellipsoid(points, blob) if blob.shape == "ellipsoid" else _capsule(points, blob)
        thin = (
            min(blob.radii)
            if blob.shape == "ellipsoid" and blob.radii
            else min(r for r in (blob.start_radius, blob.end_radius or blob.start_radius) if r)
        )
        k = max(min(shape.blend_mm, 1.5 * abs(thin)), 1e-3)
        if field is None:
            field = d
        else:
            h = np.maximum(k - np.abs(field - d), 0) / k
            field = np.minimum(field, d) - h * h * k / 4
    assert field is not None
    removed = np.zeros(points.shape[:3], dtype=bool)
    for blob in shape.blobs:
        if blob.operation == "cut":
            d = _ellipsoid(points, blob) if blob.shape == "ellipsoid" else _capsule(points, blob)
            field = np.maximum(field, -d)
            removed |= d < 0
    for blob in added if removed.any() else []:
        d = _ellipsoid(points, blob) if blob.shape == "ellipsoid" else _capsule(points, blob)
        skin = (d < 0) & (d > -0.3 * abs(d.min()))  # A hollowed part keeps its skin, a deleted one does not.
        if skin.any() and removed[skin].mean() > MOST_OF_IT:
            raise ValueError(f"a cut removes almost all of '{blob.part}'. Make the cut smaller or leave it out")

    grid = -field
    nx, ny, nz = grid.shape

    def level(x: float, y: float, z: float) -> float:
        fx, fy, fz = (x - low[0]) / step, (y - low[1]) / step, (z - low[2]) / step
        if not (0 <= fx < nx - 1 and 0 <= fy < ny - 1 and 0 <= fz < nz - 1):
            return -1.0
        i, j, k = int(fx), int(fy), int(fz)
        u, v, w = fx - i, fy - j, fz - k
        c = cells[i][j]
        c2 = cells[i + 1][j]
        d1 = cells[i][j + 1]
        d2 = cells[i + 1][j + 1]
        near = (c[k] * (1 - u) + c2[k] * u) * (1 - v) + (d1[k] * (1 - u) + d2[k] * u) * v
        far = (c[k + 1] * (1 - u) + c2[k + 1] * u) * (1 - v) + (d1[k + 1] * (1 - u) + d2[k + 1] * u) * v
        return near * (1 - w) + far * w

    cells = grid.tolist()
    solid = manifold3d.Manifold.level_set(level, [*low, *high], step * 1.1)
    if solid.is_empty():
        raise ValueError("the shapes do not form a solid")
    pieces = sorted(solid.decompose(), key=lambda s: -s.volume())
    if len(pieces) > 1 and pieces[1].volume() > 0.03 * pieces[0].volume():
        raise ValueError("the shapes form separate pieces: make neighbouring parts overlap")
    body = pieces[0]
    box = body.bounding_box()
    height = box[5] - box[2]
    body = body.trim_by_plane((0, 0, 1), box[2] + 0.03 * height)
    body = max(body.decompose(), key=lambda s: s.volume())

    mesh = centred(to_trimesh(body))
    wanted, now = np.array(size.as_list()), mesh.extents
    ratio = wanted / now
    spread = ratio.max() / ratio.min()
    if spread <= 1.35 or len(stated_axes) == 3:
        scale = ratio
    else:
        keep = [ratio["xyz".index(a)] for a in stated_axes] or [float(np.median(ratio))]
        scale = np.full(3, keep[0])
        for a in stated_axes:
            scale["xyz".index(a)] = ratio["xyz".index(a)]
        if spread <= 2:  # A slightly wrong depth is squeezed into the planned range instead of failing again and again.
            scale = np.clip(scale, 0.75 * ratio, 1.25 * ratio)
    mesh.apply_scale(scale)
    return centred(to_trimesh(to_manifold(mesh).simplify(0.02)))
