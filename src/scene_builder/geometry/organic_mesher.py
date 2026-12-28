"""Turns blended simple shapes (a safe JSON list) into one closed organic mesh."""

from __future__ import annotations

import itertools
from collections.abc import Callable

import manifold3d
import numpy as np
import trimesh

from ..contracts.agent_messages import Blob, OrganicShape
from ..contracts.scene_plan import Size
from .joining import closed_after_rounding
from .meshes import centred, to_manifold, to_trimesh, without_hidden_hollows

GRID = 128  # Steps along the longest side
MOST_CELLS = 1_300_000
BENDS = 8  # Straight pieces in a bent rod
MOST_PARTS = 200
MOST_OF_IT = 0.5
TOUCH_GAP = 0.03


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


def _path(blob: Blob) -> tuple[np.ndarray, np.ndarray]:
    """The middle line of a capsule and its radius along the way. With `via` it is a smooth curve through that point."""
    if blob.start is None or blob.end is None or not blob.start_radius:
        raise ValueError(f"capsule '{blob.part}' needs start, end and start_radius")
    a, b = np.array(blob.start, dtype=float), np.array(blob.end, dtype=float)
    r1 = max(blob.start_radius, 0.3)
    r2 = max(blob.end_radius if blob.end_radius is not None else r1, 0.3)
    if blob.via is None:
        return np.array([a, b]), np.array([r1, r2])
    t = np.linspace(0, 1, BENDS + 1)[:, None]
    pull = 2 * np.array(blob.via, dtype=float) - (a + b) / 2
    return (1 - t) ** 2 * a + 2 * t * (1 - t) * pull + t**2 * b, r1 + (r2 - r1) * t[:, 0]


def _capsule(p: np.ndarray, blob: Blob) -> np.ndarray:
    points, radii = _path(blob)
    nearest = np.full(p.shape[:-1], np.inf)
    for a, b, r1, r2 in zip(points[:-1], points[1:], radii[:-1], radii[1:], strict=True):
        line = b - a
        t = np.clip(((p - a) @ line) / max(float(line @ line), 1e-9), 0, 1)
        nearest = np.minimum(nearest, np.linalg.norm(p - (a + t[..., None] * line), axis=-1) - (r1 + (r2 - r1) * t))
    return nearest


def _distance(p: np.ndarray, blob: Blob) -> np.ndarray:
    return _ellipsoid(p, blob) if blob.shape == "ellipsoid" else _capsule(p, blob)


def _bounds(blob: Blob, turn: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    if blob.shape == "ellipsoid":
        c, r = np.array(blob.center or [0, 0, 0], float), np.full(3, max(np.abs(blob.radii or [1])))
        low, high = c - r, c + r
    else:
        points, radii = _path(blob)
        low, high = points.min(axis=0) - radii.max(), points.max(axis=0) + radii.max()
    corners = np.array(list(itertools.product(*zip(low, high, strict=True)))) @ turn.T
    return corners.min(axis=0), corners.max(axis=0)


def _is_centred(blob: Blob) -> bool:
    """A part in the middle is its own mirror image. A second copy would only make it fatter."""
    places = [v for v in (blob.center, blob.start, blob.end, blob.via) if v is not None]
    tilted = blob.shape == "ellipsoid" and bool(blob.rotation_deg) and any(blob.rotation_deg[1:])  # type: ignore[index]
    return not tilted and all(abs(v[0]) < 0.05 for v in places)


def _copies(blob: Blob) -> list[np.ndarray]:
    """One matrix per copy: turned around the middle line, and mirrored left to right."""
    sides = [np.eye(3)]
    if blob.mirror and not _is_centred(blob):
        sides.append(np.diag([-1.0, 1.0, 1.0]))
    count = blob.ring or 1
    return [_turn([0, 0, 360 * i / count]) @ side for i in range(count) for side in sides]


def _thinnest(blob: Blob) -> float:
    if blob.shape == "ellipsoid":
        return abs(min(blob.radii or [1], key=abs))
    return max(0.6, min(r for r in (blob.start_radius, blob.end_radius) if r))


def build_organic(shape: OrganicShape, size: Size, stated_axes: list[str]) -> trimesh.Trimesh:
    """Blends the shapes, keeps the main body, gives it a flat foot and scales it to size."""
    parts = [(b, turn) for b in shape.blobs for turn in _copies(b)]
    added = [(b, turn) for b, turn in parts if b.operation == "add"]
    if not added:
        raise ValueError("at least one shape must be added")
    if len(parts) > MOST_PARTS:
        raise ValueError(f"{len(parts)} parts with all copies are too many: use at most {MOST_PARTS}")
    lows, highs = zip(*(_bounds(b, turn) for b, turn in added), strict=True)
    low, high = np.min(lows, axis=0) - shape.blend_mm - 1, np.max(highs, axis=0) + shape.blend_mm + 1
    span = high - low
    if span.max() > 2000:
        raise ValueError("shape is far too large")
    step = max(float(span.max() / GRID), float(np.prod(span) / MOST_CELLS) ** (1 / 3))
    counts = np.ceil(span / step).astype(int) + 1
    axes = [low[i] + step * np.arange(counts[i]) for i in range(3)]

    def near(blob: Blob, turn: np.ndarray, margin: float) -> tuple[tuple[slice, ...], np.ndarray]:
        """The part of the grid around one shape, and the distances there. The rest cannot matter."""
        first, last = _bounds(blob, turn)
        start = np.clip(np.floor((first - margin - low) / step).astype(int), 0, counts)
        stop = np.clip(np.ceil((last + margin - low) / step).astype(int) + 1, 0, counts)
        box = tuple(slice(int(a), int(b)) for a, b in zip(start, stop, strict=True))
        points = np.stack(np.meshgrid(*(axes[i][box[i]] for i in range(3)), indexing="ij"), axis=-1)
        return box, _distance(points @ turn, blob)

    # The blend is limited by the thinnest shape, so ears and tails do not melt away.
    field = np.full(tuple(counts), float(span.max()))
    for blob, turn in added:
        blend = shape.blend_mm if blob.blend_mm is None else blob.blend_mm
        k = max(min(blend, 1.5 * _thinnest(blob)), 1e-3)
        box, d = near(blob, turn, 2 * k + 3 * step)
        h = np.maximum(k - np.abs(field[box] - d), 0) / k
        field[box] = np.minimum(field[box], d) - h * h * k / 4
    removed = np.zeros(tuple(counts), dtype=bool)
    for blob, turn in parts:
        if blob.operation == "cut":
            box, d = near(blob, turn, 3 * step)
            field[box] = np.maximum(field[box], -d)
            removed[box] |= d < 0
    for blob, turn in added if removed.any() else []:
        box, d = near(blob, turn, 0)
        skin = (d < 0) & (d > -0.3 * abs(d.min()))  # A hollowed part keeps its skin, a deleted one does not.
        if skin.any() and removed[box][skin].mean() > MOST_OF_IT:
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
        if abs(c[k]) > far_away:  # Far from the surface only the sign counts, and most places are far.
            return c[k]
        c2 = cells[i + 1][j]
        d1 = cells[i][j + 1]
        d2 = cells[i + 1][j + 1]
        near = (c[k] * (1 - u) + c2[k] * u) * (1 - v) + (d1[k] * (1 - u) + d2[k] * u) * v
        far = (c[k + 1] * (1 - u) + c2[k + 1] * u) * (1 - v) + (d1[k + 1] * (1 - u) + d2[k + 1] * u) * v
        return near * (1 - w) + far * w

    cells, far_away = grid.tolist(), 4 * step
    # The last tries are only for shapes that still would not be closed as STL: a hair thicker, then a coarser surface.
    for shift, coarser in ((0.0, 1.0), (0.06, 1.0), (0.1, 1.5)):
        mesh = _surface(level, low, high, step * coarser, shift * step, added)
        mesh = _apart(_scaled(mesh, size, stated_axes))
        if closed_after_rounding(mesh):
            break
    return mesh


def _apart(mesh: trimesh.Trimesh) -> trimesh.Trimesh:
    """Where two parts only just touch, they share points, and an STL file cannot say which side is which.

    Such points move a little into their own part.
    """
    _, group, count = np.unique(np.round(mesh.vertices, 4), axis=0, return_inverse=True, return_counts=True)
    shared = count[group.ravel()] > 1
    if not shared.any():
        return mesh
    out = mesh.copy()
    out.vertices[shared] -= TOUCH_GAP * mesh.vertex_normals[shared]
    return out


def _surface(
    level: Callable[[float, float, float], float],
    low: np.ndarray,
    high: np.ndarray,
    step: float,
    shift: float,
    added: list[tuple[Blob, np.ndarray]],
) -> trimesh.Trimesh:
    """The main body with a flat foot. Loose parts are named, so the modeller can repair them."""
    solid = manifold3d.Manifold.level_set(level, [*low, *high], step * 1.1, shift)
    if solid.is_empty():
        raise ValueError("the shapes do not form a solid")
    pieces = sorted(solid.decompose(), key=lambda s: -s.volume())
    if len(pieces) > 1 and pieces[1].volume() > 0.03 * pieces[0].volume():
        loose = to_trimesh(pieces[1]).vertices[::20]
        name = min(added, key=lambda part: float(np.abs(_distance(loose @ part[1], part[0])).mean()))[0].part
        raise ValueError(
            f"the shapes form separate pieces: '{name}' does not touch the rest. Make neighbouring parts overlap"
        )
    body = pieces[0]
    box = body.bounding_box()
    height = box[5] - box[2]
    body = body.trim_by_plane((0, 0, 1), box[2] + 0.03 * height)
    body = max(body.decompose(), key=lambda s: s.volume())

    mesh, _ = without_hidden_hollows(to_trimesh(body))  # Air pockets between leaves cannot be seen or printed.
    return centred(mesh)


def _is_long(size: np.ndarray) -> bool:
    return bool(max(size[0], size[1]) > 1.25 * min(size[0], size[1]))


def _scaled(mesh: trimesh.Trimesh, size: Size, stated_axes: list[str]) -> trimesh.Trimesh:
    wanted, now = np.array(size.as_list()), mesh.extents
    if _is_long(wanted) and _is_long(now) and (wanted[0] > wanted[1]) != (now[0] > now[1]):
        # The plan gives the length from left to right, but the animal was modelled facing the front: turn it.
        mesh.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, [0, 0, 1]))
        mesh = centred(mesh)
        now = mesh.extents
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
