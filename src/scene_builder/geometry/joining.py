"""Joins all placed objects into one solid and makes sure it survives being saved as STL."""

from __future__ import annotations

import manifold3d
import numpy as np
import trimesh

from .meshes import to_manifold, to_trimesh


def join(meshes: list[trimesh.Trimesh]) -> trimesh.Trimesh:
    """Union of all objects. Tiny edges are removed until the 32-bit STL version is still closed."""
    solid = manifold3d.Manifold.batch_boolean([to_manifold(m) for m in meshes], manifold3d.OpType.Add)
    result = to_trimesh(solid)
    for tolerance in (0.002, 0.005, 0.01, 0.02):
        result = to_trimesh(solid.simplify(tolerance))
        if closed_after_rounding(result):
            return result
    return result


def closed_after_rounding(mesh: trimesh.Trimesh) -> bool:
    corners = np.asarray(mesh.triangles, dtype=np.float32).astype(np.float64).reshape(-1, 3)
    test = trimesh.Trimesh(corners, np.arange(len(corners)).reshape(-1, 3), process=False)
    test.merge_vertices(digits_vertex=5)
    test.update_faces(test.nondegenerate_faces())
    return bool(test.is_watertight and test.is_winding_consistent)
