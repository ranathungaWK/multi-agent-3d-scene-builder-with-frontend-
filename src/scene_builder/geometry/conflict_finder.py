"""Finds requests that are physically impossible and makes the smallest change that fixes them."""

from __future__ import annotations

from ..contracts.scene_plan import BASE, MOST_OBJECTS, Base, Conflict, Feature, ScenePlan, Size

PRINTER_MM = 200.0
WALL = 1.2
CLEARANCE = 0.2
RAIL_ABOVE = 15.0
RAIL = 1.9  # A 2 mm handrail beside the steps, overlapping them by 0.1 mm.
AXES = ("x", "y", "z")


def _round(value: float) -> float:
    return round(value, 3)


def tidy(plan: ScenePlan) -> ScenePlan:
    """Fills gaps the planner may leave: copies, missing base, missing supports, part sizes."""
    plan = _expand_copies(plan.model_copy(deep=True))
    for o in plan.objects:
        if any(f.kind == "steps" for f in o.features):
            o.stated_axes = []  # Steps are measured one by one, because a handrail changes the outer size.
            steps = next(f for f in o.features if f.kind == "steps")
            if steps.handrail_side and steps.width:
                o.size_mm.x = max(o.size_mm.x, _round(steps.width + RAIL))
                if steps.height:  # The rail also rises above the top step.
                    o.size_mm.z = max(o.size_mm.z, _round(steps.count * steps.height + RAIL_ABOVE))
        for f in o.features:  # An upright pipe has an exact bore, which is measured like any drilled hole.
            if f.kind == "opening" and f.axis == "z" and f.diameter and o.method == "cad":
                f.kind = "hole"
        o.stated_axes = sorted(set(o.stated_axes))
        if o.inside == BASE:  # Nothing can be inside a flat plate: it stands on it.
            o.inside = None
        if o.inside:
            o.support = None
        if any(r.subject == o.name and r.target == o.support and r.kind != "not_touching" for r in plan.relations):
            o.support = None  # A bench beside the table does not stand on the table.
        if o.support == BASE:
            o.support = None
    _stand_on_flat_object(plan)
    roots = [o for o in plan.objects if not o.support and not o.inside]
    if plan.base and not plan.base.stated and len(roots) > 1:  # Leave room beside a large object.
        need = sum((o.size_mm.x + 8) * (o.size_mm.y + 8) for o in roots) / 0.6
        grow = (need / (plan.base.width * plan.base.depth)) ** 0.5
        if grow > 1:
            plan.base.width = max(plan.base.width, min(PRINTER_MM, _round(plan.base.width * grow)))
            plan.base.depth = max(plan.base.depth, min(PRINTER_MM, _round(plan.base.depth * grow)))
    if plan.base is None and len(roots) > 1:
        width = sum(o.size_mm.x for o in roots) + 8 * (len(roots) + 1)
        depth = sum(o.size_mm.y for o in roots) + 8 * (len(roots) + 1)
        plan.base = Base(width=min(PRINTER_MM, _round(width)), depth=min(PRINTER_MM, _round(depth)))
        plan.assumptions.append("A thin base was added, because separate objects must form one piece.")
    return plan


def _stand_on_flat_object(plan: ScenePlan) -> None:
    """A flat object that covers nearly the whole base, such as a tray or a board, carries the others. Beside it there
    would be no room. An object that the request places next to it is left alone."""
    if plan.base is None or plan.base.stated:
        return
    roots = [o for o in plan.objects if not o.support and not o.inside]
    for flat in roots:
        s = flat.size_mm
        if s.x * s.y < 0.6 * plan.base.width * plan.base.depth or s.z > 0.2 * min(s.x, s.y):
            continue
        for o in roots:
            beside = any({r.subject, r.target} == {o.name, flat.name} for r in plan.relations)
            if o is not flat and not beside and o.size_mm.x < 0.7 * s.x and o.size_mm.y < 0.7 * s.y:
                o.support = flat.name
                plan.assumptions.append(f"{o.name} stands on {flat.name}, which covers the whole ground.")
        return


def _expand_copies(plan: ScenePlan) -> ScenePlan:
    """Writes "ball, 5 copies" out as ball_1 to ball_5. Very large numbers are reduced and reported."""
    if all(o.copies == 1 for o in plan.objects):
        return plan
    spare = MOST_OBJECTS - len(plan.objects)
    taken = set(plan.names())
    objects = []
    for o in plan.objects:
        wanted, o.copies = o.copies, 1
        extra = min(wanted - 1, spare)
        spare -= extra
        objects.append(o)
        number = 1
        for _ in range(extra):
            while f"{o.group[:34]}_{number}" in taken:
                number += 1
            twin = o.model_copy(deep=True, update={"name": f"{o.group[:34]}_{number}"})
            taken.add(twin.name)
            objects.append(twin)
            plan.relations += [
                r.model_copy(update={"subject": twin.name}) for r in list(plan.relations) if r.subject == o.name
            ]
        if extra < wanted - 1:
            plan.conflicts.append(
                Conflict(
                    problem=f"{wanted} x {o.group} is more than the {MOST_OBJECTS} objects one scene can have.",
                    change=f"{extra + 1} of them are built.",
                    rejected_option="Joining them into one lump would not be separate objects.",
                    original_numbers=[wanted],
                    objects=[o.group],
                )
            )
    plan.objects = objects
    return plan


def resolve(plan: ScenePlan) -> ScenePlan:
    """Returns a plan that can be built, with every change recorded as a conflict."""
    plan = tidy(plan)
    noted, plan.conflicts = plan.conflicts, []
    for o in plan.objects:
        if o.features:  # Holes, openings, steps and shelves need exact shapes, also in a natural thing like a log.
            o.method = "cad"
    for o in plan.objects:
        if o.inside and o.inside != BASE:
            _fit_inside(plan, o.name, o.inside)
    for o in plan.objects:
        _thick_enough(plan, o.name)
        _fit_holes(plan, o.name)
    _fit_base(plan)
    _fit_printer(plan)
    empty = ("", "none", "n/a", "null")
    kept = [c for c in noted if c.change.strip().lower().rstrip(".") not in empty]
    # Where code has found and solved the contradiction, the planner's own guess about it would only confuse.
    kept = [
        c
        for c in kept
        if not any(
            set(c.objects) <= set(x.objects)
            and set(c.original_numbers) <= set(x.original_numbers)
            and x.original_numbers
            for x in plan.conflicts
        )
    ]
    same = {c.problem for c in kept}
    plan.conflicts = kept + [c for c in plan.conflicts if c.problem not in same]
    return plan


def _fit_inside(plan: ScenePlan, inner_name: str, outer_name: str) -> None:
    inner, outer = plan.get(inner_name), plan.get(outer_name)
    margin = 2 * WALL + CLEARANCE
    ball = "ball" in inner.group or "sphere" in inner.group or "ball" in inner.description.lower()
    for axis in AXES:
        have, need = getattr(outer.size_mm, axis), getattr(inner.size_mm, axis) + margin
        if need <= have + 1e-6:
            continue
        if axis not in outer.stated_axes:
            setattr(outer.size_mm, axis, _round(need))
            continue
        limit = have - margin
        size = getattr(inner.size_mm, axis)
        shrink, widen = (size - limit) / size, (need - have) / have
        old_inner, old_outer = size, have
        if (shrink <= widen or axis not in inner.stated_axes) and limit > 0:
            factor = limit / size
            for a in AXES if ball or inner.method == "organic" else (axis,):
                setattr(inner.size_mm, a, _round(getattr(inner.size_mm, a) * factor))
            for a in AXES:  # Sizes of the box that nobody asked for follow the smaller content.
                if a not in outer.stated_axes:
                    setattr(outer.size_mm, a, _round(getattr(inner.size_mm, a) + margin))
            change = f"{inner_name} was reduced from {old_inner:g} mm to {limit:g} mm ({shrink:.1%} smaller)."
            other = f"Enlarging {outer_name} to {need:g} mm would have been a {widen:.1%} change."
        else:
            setattr(outer.size_mm, axis, _round(need))
            change = f"{outer_name} was enlarged from {old_outer:g} mm to {need:g} mm ({widen:.1%} larger)."
            other = f"Reducing {inner_name} to {max(limit, 0):g} mm would have been a {shrink:.1%} change."
        plan.conflicts.append(
            Conflict(
                problem=f"{inner_name} is {old_inner:g} mm but must fit inside {outer_name}, which is "
                f"{old_outer:g} mm wide with walls of at least {WALL} mm.",
                change=change,
                rejected_option=other,
                original_numbers=[old_inner, old_outer],
                objects=[inner_name, outer_name],
            )
        )
    size = outer.size_mm
    outer.cavity_mm = Size(x=_round(size.x - 2 * WALL), y=_round(size.y - 2 * WALL), z=_round(size.z - 2 * WALL))


def _thick_enough(plan: ScenePlan, name: str) -> None:
    """Something thinner than the thinnest printable wall can never pass, whatever a modeller tries."""
    size = plan.get(name).size_mm
    for axis in AXES:
        old = getattr(size, axis)
        if old >= WALL:
            continue
        setattr(size, axis, WALL)
        plan.conflicts.append(
            Conflict(
                problem=f"{name} is {old:g} mm thick, but the thinnest printable wall is {WALL} mm.",
                change=f"It was made {WALL} mm thick.",
                rejected_option=f"Keeping {old:g} mm would break or disappear in the print.",
                original_numbers=[old],
                objects=[name],
            )
        )


def _fit_holes(plan: ScenePlan, name: str) -> None:
    o = plan.get(name)
    for f in o.features:
        if f.kind != "hole" or not f.diameter:
            continue
        across = [getattr(o.size_mm, a) for a in AXES if a != f.axis]
        limit = _round(min(across) - 2 * WALL)
        if f.diameter > limit > 0:
            old = f.diameter
            f.diameter = limit
            plan.conflicts.append(
                Conflict(
                    problem=f"A {old:g} mm hole does not fit in {name}, which is {min(across):g} mm across.",
                    change=f"The hole was reduced to {limit:g} mm, which leaves {WALL} mm walls.",
                    rejected_option=f"Enlarging {name} would change its stated size.",
                    original_numbers=[old],
                    objects=[name],
                )
            )


def _fit_base(plan: ScenePlan) -> None:
    if plan.base is None:
        return
    roots = [o for o in plan.objects if not o.support and not o.inside]
    for axis, field in (("x", "width"), ("y", "depth")):
        need, have = max(getattr(o.size_mm, axis) for o in roots), getattr(plan.base, field)
        if need <= have + 1e-6:
            continue
        if plan.base.stated:
            plan.conflicts.append(
                Conflict(
                    problem=f"The base {field} is {have:g} mm, but an object on it is {need:g} mm.",
                    change=f"The base {field} was enlarged to {need:g} mm.",
                    rejected_option="Shrinking the object would change its stated size.",
                    original_numbers=[have],
                    objects=[BASE],
                )
            )
        setattr(plan.base, field, _round(need))


def _stack_height(plan: ScenePlan, name: str) -> float:
    o = plan.get(name)
    own = o.size_mm.z
    return own + (_stack_height(plan, o.support) if o.support else 0.0)


def _fit_printer(plan: ScenePlan) -> None:
    base = plan.base
    height = max(_stack_height(plan, o.name) for o in plan.objects) + (base.thickness if base else 0)
    wide = max([base.width if base else 0, *(o.size_mm.x for o in plan.objects)])
    deep = max([base.depth if base else 0, *(o.size_mm.y for o in plan.objects)])
    largest = max(height, wide, deep)
    if largest <= PRINTER_MM:
        return
    factor = 0.995 * PRINTER_MM / largest
    originals = [getattr(o.size_mm, a) for o in plan.objects for a in o.stated_axes]
    originals += [n for o in plan.objects for f in o.features for n in f.numbers()]
    if base and base.stated:
        originals += [base.width, base.depth]
    for o in plan.objects:
        o.size_mm = _scaled(o.size_mm, factor)
        if o.cavity_mm:
            o.cavity_mm = _scaled(o.cavity_mm, factor)
        o.features = [_scaled_feature(f, factor) for f in o.features]
    if base:
        base.width, base.depth = _round(base.width * factor), _round(base.depth * factor)
        base.thickness = max(WALL, _round(base.thickness * factor))
    plan.conflicts.append(
        Conflict(
            problem=f"The scene would be {largest:g} mm, larger than the {PRINTER_MM:g} mm printing limit.",
            change=f"The whole scene was scaled to {factor:.1%} of the requested size.",
            rejected_option="Shrinking only one object would change the proportions.",
            original_numbers=originals,
            objects=plan.names(),
        )
    )


def _scaled(size: Size, k: float) -> Size:
    return Size(x=_round(size.x * k), y=_round(size.y * k), z=_round(size.z * k))


def _scaled_feature(f: Feature, k: float) -> Feature:
    f = f.model_copy()
    for name in ("diameter", "width", "depth", "height"):
        value = getattr(f, name)
        if value is not None:
            setattr(f, name, _round(value * k))
    return f
