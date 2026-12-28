"""Turns rough hints and relations into exact positions that touch, fit and do not collide."""

from __future__ import annotations

import numpy as np
import trimesh

from ..contracts.agent_messages import PositionHint
from ..contracts.scene_plan import BASE, Placement, Relation, ScenePlan
from .directions import MIN_GAP, gap_xy, relation_error
from .meshes import placed

SINK = 0.1  # Objects sink this far into their support, so the join is solid.


class PlacementProblem(ValueError):
    """No valid position exists. The message says why, so an agent can react."""


def _heights(mesh: trimesh.Trimesh, xy: np.ndarray, start_z: float, up: bool) -> np.ndarray:
    """Height of the first surface met from start_z, going up or down. NaN where nothing is hit."""
    origins = np.column_stack([xy, np.full(len(xy), start_z)])
    ways = np.tile([0.0, 0.0, 1.0 if up else -1.0], (len(xy), 1))
    points, rays, _ = mesh.ray.intersects_location(origins, ways, multiple_hits=False)
    out = np.full(len(xy), np.nan)
    out[rays] = points[:, 2]
    return out


def drop_height(item: trimesh.Trimesh, support: trimesh.Trimesh, inside: bool) -> float:
    """The z that lets an object, already at its x and y, rest on (or inside) its support."""
    low, high = item.bounds
    gx, gy = np.meshgrid(np.linspace(low[0], high[0], 41), np.linspace(low[1], high[1], 41))
    grid = np.column_stack([gx.ravel(), gy.ravel()])
    foot = item.vertices[item.vertices[:, 2] < low[2] + 0.05][:, :2]
    xy = np.vstack([grid, foot[:: max(1, len(foot) // 500)]])
    under = _heights(item, xy, low[2] - 1.0, up=True)
    under[len(grid) :] = low[2]
    start = support.bounds.mean(axis=0)[2] if inside else support.bounds[1][2] + 1.0
    top = _heights(support, xy, float(start), up=False)
    both = np.isfinite(under) & np.isfinite(top)
    if not both.any():
        raise PlacementProblem("the object is not above its support")
    return float((top - under)[both].max() + low[2] - SINK)


def _order(plan: ScenePlan, locked: dict[str, Placement], meshes: dict[str, trimesh.Trimesh]) -> list[str]:
    def depth(name: str) -> int:
        parent = plan.parent(name)
        return 0 if parent in (None, BASE) else 1 + depth(str(parent))

    def area(name: str) -> float:
        e = meshes[name].extents
        return float(e[0] * e[1])

    names = [n for n in plan.names() if n in meshes]
    return sorted(names, key=lambda n: (depth(n), n not in locked, -area(n)))


def solve(
    plan: ScenePlan,
    meshes: dict[str, trimesh.Trimesh],
    hints: list[PositionHint],
    locked: dict[str, Placement] | None = None,
    old_bounds: dict[str, np.ndarray] | None = None,
) -> list[Placement]:
    """Finds the valid position nearest to each hint. Raises PlacementProblem if there is none."""
    locked = locked or {}
    wish = {h.object: h for h in hints}
    order = _order(plan, locked, meshes)
    random = np.random.default_rng(7)
    problem = PlacementProblem("no objects to place")
    for attempt in range(25):
        try:
            return _try(plan, meshes, wish, locked, old_bounds or {}, order, attempt, random)
        except PlacementProblem as error:
            if attempt == 0:
                problem = error
    raise problem


def _try(
    plan: ScenePlan,
    meshes: dict[str, trimesh.Trimesh],
    wish: dict[str, PositionHint],
    locked: dict[str, Placement],
    old_bounds: dict[str, np.ndarray],
    order: list[str],
    attempt: int,
    random: np.random.Generator,
) -> list[Placement]:
    done: dict[str, Placement] = {}
    world: dict[str, trimesh.Trimesh] = {}
    if BASE in meshes:
        world[BASE] = meshes[BASE]
    for name in order:
        parent = plan.parent(name)
        if parent is None:
            done[name] = Placement(object=name, x=0, y=0, z=0, rotation_deg=0)
            world[name] = meshes[name]
            continue
        if parent not in world:
            raise PlacementProblem(f"{name} needs {parent}, which is not built")
        support = world[parent]
        inside = plan.get(name).inside == parent
        hint = wish.get(name)
        turn = locked[name].rotation_deg if name in locked else (hint.rotation_deg if hint else 0.0)
        local = placed(meshes[name], 0, 0, 0, turn)
        if name in locked:
            x, y = locked[name].x, locked[name].y
        elif inside:
            middle = support.bounds.mean(axis=0)
            x, y = float(middle[0]), float(middle[1])
        else:
            goal = np.array([hint.x, hint.y]) if hint else support.bounds.mean(axis=0)[:2]
            if attempt:
                goal = goal + random.normal(0, 4 * attempt, 2)
            x, y = _nearest(plan, name, parent, local, support, world, old_bounds, goal)
        item = local.copy()
        item.apply_translation([x, y, 0])
        z = drop_height(item, support, inside)
        done[name] = Placement(object=name, x=round(x, 3), y=round(y, 3), z=round(z, 4), rotation_deg=turn)
        p = done[name]
        world[name] = placed(meshes[name], p.x, p.y, p.z, turn)
    return [done[n] for n in plan.names() if n in done]


def _nearest(
    plan: ScenePlan,
    name: str,
    parent: str,
    local: trimesh.Trimesh,
    support: trimesh.Trimesh,
    world: dict[str, trimesh.Trimesh],
    old_bounds: dict[str, np.ndarray],
    goal: np.ndarray,
) -> tuple[float, float]:
    box, area = local.bounds, support.bounds
    half = local.extents[:2] / 2
    top = (area[1] - area[0])[:2] / 2
    if parent != BASE and (half <= 2 * top).all():  # A larger cube may stand on a smaller one, with an overhang.
        half = np.minimum(half, top)
    room = top - half * (1.0 if parent == BASE else 0.7)
    if (room < -1e-6).any():
        raise PlacementProblem(
            f"{name} ({local.extents[0]:.1f} x {local.extents[1]:.1f} mm) is too large for {parent} "
            f"({support.extents[0]:.1f} x {support.extents[1]:.1f} mm)"
        )
    room = np.maximum(room, 0)
    middle = area.mean(axis=0)[:2]
    counts = np.clip(np.ceil(2 * room / 1.0).astype(int) + 1, 1, 161)
    xs = np.linspace(middle[0] - room[0], middle[0] + room[0], counts[0])
    ys = np.linspace(middle[1] - room[1], middle[1] + room[1], counts[1])
    gx, gy = np.meshgrid(xs, ys)
    spots = np.column_stack([gx.ravel(), gy.ravel()])
    if parent != BASE:
        level = _flat_spots(spots, half, support)
        spots = level if len(level) or not _is_round_on_top(support) else _highest_point(support)
        if not len(spots):
            raise PlacementProblem(f"{parent} has no flat place large enough for {name}")
    spots = spots[np.argsort(((spots - goal) ** 2).sum(axis=1), kind="stable")]

    neighbours = [n for n in world if n not in (BASE, parent) and _same_level(plan, n, parent)]
    rules = [r for r in plan.relations if name in (r.subject, r.target)]
    rules = [r for r in rules if (r.target if r.subject == name else r.subject) in world]
    blocked = {"space": 0, "relation": 0}
    for spot in spots:
        here = box + np.array([spot[0], spot[1], 0.0])
        if any(gap_xy(here, world[n].bounds) < MIN_GAP for n in neighbours):
            blocked["space"] += 1
            continue
        if all(_error(r, name, here, world, old_bounds) <= 0.01 for r in rules):
            return float(spot[0]), float(spot[1])
        blocked["relation"] += 1
    size = _size_that_fits(name, parent, local, area, world, old_bounds, neighbours, rules) if blocked["space"] else ""
    advice = size + f"If {name} stands on one of these objects, for example on a tray, set that object as its support"
    if parent != BASE:
        advice = f"If {name} belongs next to {parent} and not on it, use a move with the kind beside"
    wanted = ", ".join(f"{r.subject} {r.kind} {r.target}" for r in rules) or "no relations"
    raise PlacementProblem(
        f"no free place on {parent} for {name} ({local.extents[0]:.0f} x {local.extents[1]:.0f} mm) with "
        f"{wanted}. {blocked['space']} places collide with other objects and {blocked['relation']} break a relation. "
        + advice
    )


def _size_that_fits(
    name: str,
    parent: str,
    local: trimesh.Trimesh,
    area: np.ndarray,
    world: dict[str, trimesh.Trimesh],
    old_bounds: dict[str, np.ndarray],
    neighbours: list[str],
    rules: list[Relation],
) -> str:
    """The largest size with the same proportions that has a free place, in words for the planner."""
    if parent != BASE:
        return ""
    middle, size = area.mean(axis=0)[:2], local.extents
    for percent in range(95, 20, -5):
        new = np.floor(size * percent / 100 * 10) / 10
        room = (area[1] - area[0])[:2] / 2 - new[:2] / 2
        for x in np.linspace(middle[0] - room[0], middle[0] + room[0], 21):
            for y in np.linspace(middle[1] - room[1], middle[1] + room[1], 21):
                low = np.array([x - new[0] / 2, y - new[1] / 2, local.bounds[0][2]])
                here = np.array([low, low + new])
                if any(gap_xy(here, world[n].bounds) < MIN_GAP for n in neighbours):
                    continue
                if all(_error(r, name, here, world, old_bounds) <= 0.01 for r in rules):
                    return f"{name} fits if it is made smaller: {new[0]:g} x {new[1]:g} x {new[2]:g} mm. "
    return ""


def _same_level(plan: ScenePlan, other: str, parent: str) -> bool:
    return plan.parent(other) == parent


def _error(
    rule: Relation, name: str, here: np.ndarray, world: dict[str, trimesh.Trimesh], old: dict[str, np.ndarray]
) -> float:
    if rule.subject == name:
        return relation_error(rule.kind, here, world[rule.target].bounds, old.get(name))
    return relation_error(rule.kind, world[rule.subject].bounds, here, old.get(rule.subject))


def _flat_spots(spots: np.ndarray, half: np.ndarray, support: trimesh.Trimesh) -> np.ndarray:
    """Keeps places where the support is level under the whole object."""
    corners = np.array([[0, 0], [1, 1], [1, -1], [-1, 1], [-1, -1]]) * half * 0.7
    xy = (spots[:, None, :] + corners[None]).reshape(-1, 2)
    z = _heights(support, xy, float(support.bounds[1][2] + 1), up=False).reshape(len(spots), -1)
    good = np.isfinite(z).all(axis=1)
    good[good] = np.ptp(z[good], axis=1) < 0.5
    return spots[good]


def _is_round_on_top(support: trimesh.Trimesh) -> bool:
    """A ball or a hill has no level place at all, so things balance on its highest point."""
    near_top = support.triangles_center[:, 2] > support.bounds[1][2] - 0.1 * support.extents[2]
    level = near_top & (support.face_normals[:, 2] > 0.9999)
    return bool(support.area_faces[level].sum() < 0.02 * support.extents[0] * support.extents[1])


def _highest_point(support: trimesh.Trimesh) -> np.ndarray:
    return support.vertices[[int(support.vertices[:, 2].argmax())], :2]
