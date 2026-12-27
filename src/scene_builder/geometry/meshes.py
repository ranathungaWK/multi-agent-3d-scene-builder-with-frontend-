"""Small helpers to move between trimesh (measuring) and manifold3d (joining)."""

from __future__ import annotations

import manifold3d
import numpy as np
import trimesh


def to_manifold(mesh: trimesh.Trimesh) -> manifold3d.Manifold:
    """Raises ValueError if the mesh is not closed."""
    solid = manifold3d.Manifold(
        manifold3d.Mesh64(
            vert_properties=np.asarray(mesh.vertices, dtype=np.float64),
            tri_verts=np.asarray(mesh.faces, dtype=np.uint64),
        )
    )
    if solid.status() != manifold3d.Error.NoError or solid.is_empty():
        raise ValueError(f"mesh is not a closed solid ({solid.status().name})")
    return solid


def to_trimesh(solid: manifold3d.Manifold) -> trimesh.Trimesh:
    data = solid.to_mesh64()
    return trimesh.Trimesh(np.asarray(data.vert_properties)[:, :3], np.asarray(data.tri_verts), process=False)


def signed_volume(mesh: trimesh.Trimesh) -> float:
    return float(np.einsum("ij,ij->", mesh.triangles[:, 0], np.cross(mesh.triangles[:, 1], mesh.triangles[:, 2])) / 6)


def centred(mesh: trimesh.Trimesh) -> trimesh.Trimesh:
    """Puts an object in its own standard position: centred on x and y, standing on z = 0."""
    out = mesh.copy()
    low, high = out.bounds
    out.apply_translation([-(low[0] + high[0]) / 2, -(low[1] + high[1]) / 2, -low[2]])
    return out


def placed(mesh: trimesh.Trimesh, x: float, y: float, z: float, rotation_deg: float = 0.0) -> trimesh.Trimesh:
    """Rotates about z, recentres the outline, then moves the object to its place."""
    out = mesh.copy()
    if rotation_deg:
        out.apply_transform(trimesh.transformations.rotation_matrix(np.radians(rotation_deg), [0, 0, 1]))
        out = centred(out)
    out.apply_translation([x, y, z])
    return out


def base_plate(width: float, depth: float, thickness: float) -> trimesh.Trimesh:
    return centred(trimesh.creation.box((width, depth, thickness)))


def without_crumbs(mesh: trimesh.Trimesh) -> tuple[trimesh.Trimesh, int]:
    """Removes loose bits smaller than 1% of the object. Larger loose parts are a mistake that must be corrected."""
    parts = mesh.split(only_watertight=False)
    total = abs(signed_volume(mesh))
    small = [0 < signed_volume(p) < 0.01 * total for p in parts]
    if not any(small) or all(small):
        return mesh, 0
    kept: trimesh.Trimesh = trimesh.util.concatenate(  # type: ignore[assignment]
        [p for p, tiny in zip(parts, small, strict=True) if not tiny]
    )
    return kept, sum(small)


def without_hidden_hollows(mesh: trimesh.Trimesh) -> tuple[trimesh.Trimesh, int]:
    """Fills sealed spaces inside a solid. They come from modelling mistakes and other programs count them as bodies."""
    parts = mesh.split(only_watertight=False)
    solid = [signed_volume(p) > 0 for p in parts]
    if all(solid) or not any(solid):
        return mesh, 0
    kept: trimesh.Trimesh = trimesh.util.concatenate(  # type: ignore[assignment]
        [p for p, keep in zip(parts, solid, strict=True) if keep]
    )
    return kept, len(solid) - sum(solid)
