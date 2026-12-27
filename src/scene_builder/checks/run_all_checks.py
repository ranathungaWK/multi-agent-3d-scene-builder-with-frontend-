"""Runs every check on one object or on the finished scene."""

from __future__ import annotations

from itertools import combinations
from pathlib import Path

import numpy as np
import trimesh

from ..contracts.check_results import CheckResult
from ..contracts.scene_plan import BASE, SceneObject, ScenePlan
from .basic_shape import check_basic_shape
from .closed_mesh import check_closed_mesh
from .contact import check_contact
from .counts_and_spacing import check_apart, check_handrail, check_shelves
from .one_piece import check_one_piece
from .overlap import check_overlap
from .position import check_enclosed, check_relation
from .printable import check_fits_printer, check_walls
from .round_trip import check_round_trip
from .size import check_planned_size, check_size
from .through_holes import check_hole, check_opening


def check_object(mesh: trimesh.Trimesh, item: SceneObject) -> list[CheckResult]:
    """All checks that concern one object, measured before it joins the scene."""
    closed = check_closed_mesh(mesh, item.name)
    if not closed.passed:
        return [closed]
    results = [
        closed,
        check_one_piece(mesh, item.name),
        *check_size(mesh, item),
        check_planned_size(mesh, item),
        *check_basic_shape(mesh, item),
    ]
    total = sum(f.count for f in item.features if f.kind == "hole")
    for f in item.features:
        if f.kind == "hole":
            results += check_hole(mesh, item.name, f, total)
        elif f.kind == "opening":
            results.append(check_opening(mesh, item.name, f))
        elif f.kind == "shelves":
            results.append(check_shelves(mesh, item.name, f))
        elif f.kind == "steps" and f.handrail_side:
            results.append(check_handrail(mesh, item.name, f.handrail_side))
    if item.method == "cad":
        results.append(check_walls(mesh, item.name))
    return results


def check_scene(
    plan: ScenePlan,
    world: dict[str, trimesh.Trimesh],
    scene: trimesh.Trimesh,
    scene_file: Path,
    old_bounds: dict[str, np.ndarray],
) -> list[CheckResult]:
    """All checks that concern the finished scene and the objects in it."""
    results = [check_closed_mesh(scene, "scene"), check_one_piece(scene)]
    for name in plan.names():
        parent = plan.parent(name)
        if parent and name in world and parent in world:
            results.append(check_contact(world[name], world[parent], name, parent))
            if plan.get(name).inside == parent:
                results.append(check_enclosed(world[name], world[parent], name, parent))
    for a, b in combinations(world, 2):
        results.append(check_overlap(world[a], world[b], a, b))
    for rule in plan.relations:
        if rule.subject not in world or rule.target not in world:
            continue
        if rule.kind == "not_touching":
            if BASE not in (rule.subject, rule.target):
                results.append(check_apart(world[rule.subject], world[rule.target], rule.subject, rule.target))
        else:
            results.append(check_relation(rule, world, old_bounds))
    if plan.base and BASE in world and plan.base.stated:
        for i, want in ((0, plan.base.width), (1, plan.base.depth)):
            value = float(world[BASE].extents[i])
            results.append(
                CheckResult(
                    check="size", applied_to=BASE, passed=abs(value - want) <= 0.5,
                    measured=f"{'xy'[i]} size {value:.2f} mm", limit=f"{want:g} mm, within 0.50 mm",
                )
            )  # fmt: skip
    results += [check_fits_printer(scene), check_round_trip(scene_file)]
    return results
