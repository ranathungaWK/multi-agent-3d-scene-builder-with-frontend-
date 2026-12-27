"""Check: holes stated in the prompt go right through, and their number and diameter are correct."""

from __future__ import annotations

import numpy as np
import trimesh
from scipy import ndimage

from ..contracts.check_results import CheckResult
from ..contracts.scene_plan import Feature


def hole_count(mesh: trimesh.Trimesh) -> int:
    """Holes from the Euler characteristic: X = V - E + F, holes = 1 - X / 2 for one closed surface."""
    return int(sum(1 - s.euler_number // 2 for s in mesh.split(only_watertight=False)))


def clear_openings(mesh: trimesh.Trimesh, axis: str, ground_closed: bool) -> list[float]:
    """Areas (mm2) that light passes through along an axis and that the object surrounds."""
    i = "xyz".index(axis)
    u, v = [k for k in range(3) if k != i]
    low, high = mesh.bounds
    step = max(float(max(high[u] - low[u], high[v] - low[v])) / 500, 0.04)
    a, b = np.arange(low[u] + step / 2, high[u], step), np.arange(low[v] + step / 2, high[v], step)
    ga, gb = np.meshgrid(a, b, indexing="ij")
    origins = np.zeros((ga.size, 3))
    origins[:, u], origins[:, v], origins[:, i] = ga.ravel(), gb.ravel(), high[i] + 1
    way = np.zeros(3)
    way[i] = -1
    clear = ~mesh.ray.intersects_any(origins, np.tile(way, (ga.size, 1))).reshape(ga.shape)
    padded = np.pad(clear, 1, constant_values=True)
    if ground_closed and axis != "z":
        padded[:, 0] = False  # The floor closes the bottom of a doorway.
    marks, count = ndimage.label(padded)
    outside = set(np.unique(marks[0])) | set(np.unique(marks[-1])) | set(np.unique(marks[:, -1]))
    if not (ground_closed and axis != "z"):
        outside |= set(np.unique(marks[:, 0]))
    areas = [float((marks == m).sum()) * step * step for m in range(1, count + 1) if m not in outside]
    return sorted((s for s in areas if s > 0.5), reverse=True)


def check_hole(mesh: trimesh.Trimesh, name: str, f: Feature, total: int | None = None) -> list[CheckResult]:
    """`total` is the number of holes in all directions. Holes that cross inside the object join up, and then the
    mesh has more tunnels than drilled holes, so with several directions the mesh count is only a lower limit."""
    openings = clear_openings(mesh, f.axis, ground_closed=False)
    holes = hole_count(mesh)
    block = float(mesh.volume / mesh.convex_hull.volume) > 0.75  # In a table, gaps between the legs are tunnels too.
    enough = holes == f.count if block and total in (None, f.count) else holes >= (total or f.count)
    results = [
        CheckResult(
            check="through_holes",
            applied_to=name,
            passed=enough and len(openings) == f.count,
            measured=f"{holes} holes in the mesh, {len(openings)} clear along {f.axis}",
            limit=f"{f.count}",
            advice=f"Cut exactly {f.count} hole(s) right through along the {f.axis} axis, longer than the object.",
        )
    ]
    if f.diameter and openings:
        size = float(2 * np.sqrt(openings[0] / np.pi))
        results.append(
            CheckResult(
                check="size",
                applied_to=name,
                passed=abs(size - f.diameter) <= 0.5,
                measured=f"hole diameter {size:.2f} mm",
                limit=f"{f.diameter:g} mm, within 0.50 mm",
                advice=f"The hole must be {f.diameter:g} mm across (radius {f.diameter / 2:g}).",
            )
        )
    return results


def check_opening(mesh: trimesh.Trimesh, name: str, f: Feature) -> CheckResult:
    """An arch or doorway: light must pass through along a horizontal axis. A pipe or ring that stands upright is open
    along z, so for those the view from above counts too."""
    axes = [f.axis] + [a for a in "yx" if a != f.axis]
    found = {a: len(clear_openings(mesh, a, ground_closed=True)) for a in axes}
    return CheckResult(
        check="through_holes",
        applied_to=name,
        passed=max(found.values()) >= f.count,
        measured=", ".join(f"{n} see-through along {a}" for a, n in found.items()),
        limit=f"at least {f.count} see-through opening(s)",
        advice="Cut the opening right through, longer than the object, with nothing blocking it.",
    )
