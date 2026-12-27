"""Check: the scene fits the printer, and walls are at least 1.2 mm thick (organic shapes excepted)."""

from __future__ import annotations

import numpy as np
import trimesh

from ..contracts.check_results import CheckResult

LIMIT_MM = 200.0
MIN_WALL = 1.2
ROUNDING = 0.03
PARALLEL = -0.97  # The two sides of a wall are parallel. A solid cone gets thin at its rim, which is an edge.


def thinnest_wall(mesh: trimesh.Trimesh, samples: int = 6000) -> float:
    """Measures through the material from many surface points. Sharp edges are not walls, so they are skipped."""
    points, faces = trimesh.sample.sample_surface(mesh, samples, seed=1)
    normals = mesh.face_normals[faces]
    hits, rays, exits = mesh.ray.intersects_location(points - normals * 1e-3, -normals, multiple_hits=False)
    if not len(hits):
        return 0.0
    opposite = (normals[rays] * mesh.face_normals[exits]).sum(axis=1) < PARALLEL
    if not opposite.any():
        return float(mesh.extents.min())
    thick = np.linalg.norm(hits - points[rays], axis=1)[opposite]
    return float(np.quantile(thick, 0.004))


def check_walls(mesh: trimesh.Trimesh, name: str) -> CheckResult:
    wall = thinnest_wall(mesh)
    return CheckResult(
        check="printable",
        applied_to=name,
        passed=wall >= MIN_WALL - ROUNDING,
        measured=f"thinnest wall {wall:.2f} mm",
        limit=f"at least {MIN_WALL} mm",
        advice="Make every wall, rod, leg and panel at least 1.5 mm thick.",
    )


def check_fits_printer(mesh: trimesh.Trimesh) -> CheckResult:
    text = " x ".join(f"{v:.1f}" for v in mesh.extents)
    return CheckResult(
        check="printable",
        applied_to="scene",
        passed=bool((mesh.extents <= LIMIT_MM + ROUNDING).all()),
        measured=f"{text} mm",
        limit="200 x 200 x 200 mm",
        advice="Make the scene smaller.",
    )
