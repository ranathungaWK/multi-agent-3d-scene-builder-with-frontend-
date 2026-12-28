"""The tools every setup shares: apply a plan, build one object, assemble, measure and draw.

Agents only propose. Everything that changes the scene happens here, in plain code.
"""

from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import trimesh

from ..checks.prompt_coverage import coverage_problems, unmeasured_sizes, words
from ..checks.run_all_checks import check_object, check_scene
from ..contracts.agent_messages import AuditList, Layout, OrganicShape, PlanEdit, PositionHint
from ..contracts.check_results import CheckResult, failed
from ..contracts.run_state import ObjectBuild, RunState, SceneResult
from ..contracts.scene_plan import BASE, Placement, Relation, ScenePlan
from ..geometry.conflict_finder import resolve
from ..geometry.directions import side_axis
from ..geometry.joining import join
from ..geometry.meshes import base_plate, centred, placed, without_crumbs, without_hidden_hollows
from ..geometry.organic_mesher import build_organic
from ..geometry.placement import PlacementProblem, solve
from ..geometry.renderer import all_views, legend
from ..geometry.stl_files import read_stl, write_bytes_safely, write_stl
from ..sandbox.code_review import find_lost_parts
from ..sandbox.sandbox_interface import CodeFailed, Sandbox
from ..storage.object_store import ObjectStore
from ..storage.safe_paths import inside, safe_name
from . import fault_injection
from .best_scene import keep_best

# While the prompt says one of these words, no agent may drop the see-through check.
SEE_THROUGH = re.compile(r"through|hollow|\b(arch|tunnel|tube|pipe|window|ring|opening)", re.I)

# Only things described like this may have an empty space inside that nobody can see from outside.
HOLLOW = re.compile(r"\b(hollow|empty|sealed|enclos\w*|cavity|closed (box|container|case))\b", re.I)


class Workshop:
    def __init__(self, folder: Path, state: RunState, sandbox: Sandbox, sandbox_seconds: int = 60) -> None:
        self.folder, self.state, self.sandbox, self.seconds = folder, state, sandbox, sandbox_seconds
        self.store = ObjectStore(folder / "store")

    # Plan -----------------------------------------------------------------------------------------------------

    @property
    def plan(self) -> ScenePlan:
        if self.state.plan is None:
            raise ValueError("there is no plan yet")
        return self.state.plan

    def set_plan(self, plan: ScenePlan) -> str:
        old = {name: b for name, b in self.state.builds.items()}
        self.state.plan = resolve(ScenePlan.model_validate(plan.model_dump()))
        self.state.builds = {}
        reused = 0
        for o in self.state.plan.objects:
            before = old.get(o.name)
            if before and before.build_key == o.build_key():
                self.state.builds[o.name] = before
                reused += before.status == "built"
            else:
                self.state.builds[o.name] = ObjectBuild(build_key=o.build_key())
                reused += self._reuse(o.name)
        self._outdated()
        conflicts = "".join(f" Conflict: {c.problem} {c.change}" for c in self.state.plan.conflicts)
        return f"plan with {len(self.state.plan.objects)} objects, {reused} already built.{conflicts}"

    def change_plan(self, edit: PlanEdit) -> str:
        """Applies a small change. Objects that are not named keep their exact files."""
        old = self.plan
        data = old.model_dump()
        items = {o["name"]: o for o in data["objects"]}
        for change in edit.changes:
            if change.object == BASE and data["base"] and change.new_size_mm:
                data["base"]["width"], data["base"]["depth"] = change.new_size_mm.x, change.new_size_mm.y
                continue
            if change.object not in items:
                raise ValueError(f"cannot change unknown object '{change.object}'")
            item = items[change.object]
            if change.new_size_mm:
                self._resize(data, item, change.new_size_mm.model_dump(), list(change.changed_axes))
            if change.drop_opening:
                if SEE_THROUGH.search(self.state.request):
                    raise ValueError("the prompt asks for something hollow or see-through, so the opening must stay")
                item["features"] = [f for f in item["features"] if f["kind"] != "opening"]
            if change.new_description:
                item["description"] = self._keep_parts(item["description"], change.new_description)
        for new in edit.add:
            if new.name in items:
                raise ValueError(f"'{new.name}' already exists")
            added = new.model_dump()
            twin = next((o for o in data["objects"] if o["group"] == new.group), None)
            if twin and self.state.old_plan is None and not new.stated_axes:  # A further copy looks like the others.
                added |= {k: twin[k] for k in ("description", "size_mm", "features", "method", "stated_axes")}
            data["objects"].append(added)
            for r in old.relations:  # It also shares their position rules.
                if twin and r.subject == twin["name"]:
                    data["relations"].append({"subject": new.name, "kind": r.kind, "target": r.target})
        for m in edit.moves:  # A repair may not turn the user's request into something easier.
            asked = [r for r in old.relations if r.subject == m.object and r.kind == "opposite_side_of"]
            if asked and m.kind != "opposite_side_of":
                raise ValueError(f"the user asked for {m.object} on the other side of {asked[0].target}: keep that")
        moved = {m.object for m in edit.moves}
        if moved:
            data["relations"] = [
                r for r in data["relations"] if r["kind"] == "not_touching" or r["subject"] not in moved
            ]
            data["relations"] += [{"subject": m.object, "kind": m.kind, "target": m.target} for m in edit.moves]
        gone = set(edit.remove)
        self._keep_requested(gone, {o["group"] for o in data["objects"] if o["name"] not in gone})
        data["objects"] = [o for o in data["objects"] if o["name"] not in gone]
        data["relations"] = [r for r in data["relations"] if not gone & {r["subject"], r["target"]}]
        data["assumptions"] += edit.assumptions
        self.state.locked = [n for n in self.state.locked if n not in moved | gone]
        return self.set_plan(ScenePlan.model_validate(data))

    def _keep_requested(self, gone: set[str], groups_left: set[str]) -> None:
        """An object that does not fit must become smaller. Deleting it would only hide the problem."""
        if not self.state.placement_failures or self.state.scene is not None:
            return
        said = set(words(f"{self.state.request} {self.state.edit_request or ''}"))
        for o in self.plan.objects:
            if o.name in gone and o.group not in groups_left and set(words(o.group.replace("_", " "))) & said:
                raise ValueError(f"the user asked for {o.name}, so it may not be removed: make it smaller instead")

    def _keep_parts(self, old: str, new: str) -> str:
        """A simpler description may not forget parts that the prompt names, such as the arches of a bridge."""
        said = set(words(f"{self.state.request} {self.state.edit_request or ''}"))
        lost = [w for w in dict.fromkeys(words(old)) if w in said and w not in words(new) and len(w) > 2]
        return f"{new} It must still have, as requested: {', '.join(lost)}." if lost else new

    def _resize(self, data: dict, item: dict, new: dict, axes: list[str]) -> None:
        """When editing a finished scene, sizes change relative to what was really built."""
        name = item["name"]
        measured = None
        if name in self.state.old_files:
            measured = dict(zip("xyz", self.store.get(self.state.old_files[name]).extents.tolist(), strict=True))
        for axis in "xyz":
            step = new[axis] - item["size_mm"][axis]
            if abs(step) < 1e-6:
                continue
            if measured:
                data["edit_numbers"].append(round(abs(step), 3))
                item["size_mm"][axis] = round(measured[axis] + step, 3)
                if axis in axes and axis not in item["stated_axes"]:
                    item["stated_axes"].append(axis)
            elif axis not in item["stated_axes"]:
                item["size_mm"][axis] = new[axis]

    def _outdated(self) -> None:
        self.state.scene = None

    # Building -------------------------------------------------------------------------------------------------

    def _reuse(self, name: str) -> bool:
        build = self.state.builds[name]
        found = self.store.find(build.build_key)
        if not found:
            return False
        build.file_hash, build.source, build.status, build.error = found[0], found[1], "built", ""
        build.checks = check_object(self.store.get(found[0]), self.plan.get(name))
        return True

    def build_cad(self, name: str, code: str) -> str:
        try:
            slip = find_lost_parts(code)
            if slip:
                raise CodeFailed(slip)
            data = self.sandbox.run(code, self.seconds)
            work = inside(self.folder, "work", "from_sandbox.stl")
            write_bytes_safely(work, data)
            mesh, crumbs = without_crumbs(read_stl(work))
            mesh, filled = without_hidden_hollows(mesh) if not HOLLOW.search(self._about(name)) else (mesh, 0)
            mesh = centred(mesh)
        except (CodeFailed, ValueError) as error:
            return self._failed(name, code, str(error))
        note = f" ({crumbs} loose crumbs removed)" if crumbs else ""
        note += f" ({filled} hidden hollow(s) filled)" if filled else ""
        return self._finish_build(name, code, mesh) + note

    def _about(self, name: str) -> str:
        item = self.plan.get(name)
        return "hollow" if item.cavity_mm else item.description

    def build_organic(self, name: str, shape: OrganicShape) -> str:
        source = shape.model_dump_json(exclude_none=True)
        item = self.plan.get(name)
        try:
            mesh = build_organic(shape, item.size_mm, list(item.stated_axes))
        except ValueError as error:
            return self._failed(name, source, str(error))
        return self._finish_build(name, source, mesh)

    def _failed(self, name: str, source: str, error: str) -> str:
        build = self.state.builds[name]
        build.attempts += 1
        if build.status != "built":  # A good older version is never thrown away.
            build.status, build.source = "failed", source
        build.error = error[:1200]
        return f"{name} failed: {build.error[:300]}"

    def _finish_build(self, name: str, source: str, mesh: trimesh.Trimesh) -> str:
        item, build = self.plan.get(name), self.state.builds[name]
        torn = fault_injection.tear(self.state, mesh)
        note = " (injected fault: 20 triangles deleted)" if torn is not mesh else ""
        digest = self.store.put(torn)
        mesh = self.store.get(digest)
        results = check_object(mesh, item)
        bad = failed(results)
        if bad:
            if build.status != "built":
                build.checks = results
                self.store.forget(build.build_key)
            return self._failed(name, source, "\n".join(f"{r.line()}. {r.advice}" for r in bad)) + note
        build.attempts += 1
        build.status, build.source, build.file_hash, build.checks, build.error = "built", source, digest, results, ""
        self.store.remember(build.build_key, digest, source)
        copies = [n for n, b in self.state.builds.items() if b.build_key == build.build_key and n != name]
        for other in copies:
            self._reuse(other)
        self._outdated()
        also = f", also used for {', '.join(copies)}" if copies else ""
        return f"{name} built, all {len(results)} checks passed{also}"

    # Assembling -----------------------------------------------------------------------------------------------

    def meshes(self) -> dict[str, trimesh.Trimesh]:
        out: dict[str, trimesh.Trimesh] = {}
        if self.plan.base:
            out[BASE] = base_plate(self.plan.base.width, self.plan.base.depth, self.plan.base.thickness)
        for name in self.plan.names():
            build = self.state.builds.get(name)
            if build and build.status == "built":
                out[name] = self.store.get(build.file_hash)
        return out

    def measured_facts(self) -> dict:
        """What the assembler needs to know: real sizes, supports and relations."""
        base = self.plan.base
        objects = {}
        for name, mesh in self.meshes().items():
            if name != BASE:
                e = [round(float(v), 1) for v in mesh.extents]
                parent = self.plan.parent(name) or "ground"
                objects[name] = {"width_x": e[0], "depth_y": e[1], "height_z": e[2], "stands_on": parent}
        return {
            "base": {"width_x": base.width, "depth_y": base.depth} if base else None,
            "objects": objects,
            "relations": [f"{r.subject} {r.kind} {r.target}" for r in self.plan.relations],
            "locked": {p.object: {"x": p.x, "y": p.y} for p in self.state.old_placements if p.object in self.locked()},
        }

    def locked(self) -> list[str]:
        """Objects of an earlier scene that must stay where they were."""
        return [n for n in self.state.locked if n in self.plan.names()]

    def _old_bounds(self) -> dict[str, np.ndarray]:
        if not self.state.old_plan:
            return {}
        out = {}
        for p in self.state.old_placements:
            if p.object in self.state.old_files:
                mesh = self.store.get(self.state.old_files[p.object])
                out[p.object] = placed(mesh, p.x, p.y, p.z, p.rotation_deg).bounds
        return out

    def assemble(self, layout: Layout | None) -> str:
        state, plan = self.state, self.plan
        note = fault_injection.remove_one(state)
        plan = self.plan
        meshes = self.meshes()
        if layout:
            known = set(plan.names()) | {BASE}
            state.hints = [h for h in layout.positions if h.object in known]
            for r in layout.extra_relations:
                self._add_relation(r, known)
        hints = [h for h in state.hints if h.object in meshes]
        old = {p.object: p for p in state.old_placements}
        bounds = self._old_bounds()
        for r in plan.relations:  # "The other side" has one exact meaning, so code works it out.
            if r.kind == "opposite_side_of" and r.subject in old and r.target in old:
                hints = [h for h in hints if h.object != r.subject]
                axis = side_axis(bounds[r.subject], bounds[r.target])
                hints.append(_mirrored(old[r.subject], old[r.target], axis))
        locked = {n: old[n] for n in self.locked() if n in old and n in meshes}
        missing = [n for n in plan.names() if n not in meshes]
        try:
            try:
                state.placements = solve(plan, meshes, hints, locked, bounds)
            except PlacementProblem:
                if not self._sides_to_swap():
                    raise
                state.placements = self._swap_sides(meshes, hints, locked, bounds)
        except PlacementProblem as error:
            state.problem, state.scene = str(error), None
            state.placement_failures += 1
            return f"could not place the objects: {error}"
        note += fault_injection.lift(state, plan, state.placements)
        world = self.world(meshes)
        scene = join(list(world.values()))
        state.scene_version += 1
        path = inside(self.folder, "work", "scene.stl")
        write_stl(path, scene)
        checks = check_scene(plan, world, scene, path, bounds)
        checks += [
            CheckResult(check="built", applied_to=n, passed=False, measured="not built", limit="built") for n in missing
        ]
        for name in plan.names():
            checks += state.builds[name].checks if name in meshes else []
        state.scene = SceneResult(
            version=state.scene_version,
            checks=checks,
            placements=[p.model_copy() for p in state.placements],
            file_hash=self.store.put(scene),
        )
        bad = failed(checks)
        state.problem = "\n".join(f"{r.line()}. {r.advice}" for r in bad)
        self._draw(scene, world)
        keep_best(state, state.scene)
        text = f"scene {state.scene_version}: {len(checks) - len(bad)} of {len(checks)} checks passed"
        return text + (". " + "; ".join(r.line() for r in bad[:4]) if bad else "") + (f" ({note})" if note else "")

    def _swap_sides(
        self, meshes: dict[str, trimesh.Trimesh], hints: list[PositionHint], locked: dict[str, Placement],
        bounds: dict[str, np.ndarray],
    ) -> list[Placement]:  # fmt: skip
        """If a table stands at the edge, nothing fits on its other side. Then the table moves too."""
        old, pairs = {p.object: p for p in self.state.old_placements}, self._sides_to_swap()
        moving: set[str] = set()
        for r in pairs:
            axis = side_axis(bounds[r.subject], bounds[r.target])
            on_it = {n for n in self.plan.names() if n in old and r.target in self._supports(n)}
            for name in {r.subject, r.target} | on_it:
                p = old[name]
                x, y = (-p.x, p.y) if axis == 0 else (p.x, -p.y)
                hints = [h for h in hints if h.object != name]
                hints.append(PositionHint(object=name, x=x, y=y, rotation_deg=p.rotation_deg))
            moving |= {r.target} | on_it
        found = solve(self.plan, meshes, hints, {n: p for n, p in locked.items() if n not in moving}, bounds)
        self.state.locked = [n for n in self.state.locked if n not in moving]
        names = ", ".join(sorted(n.replace("_", " ") for n in moving))
        note = f"Also moved, because there was no room on the other side: {names}."
        if note not in self.plan.assumptions:
            self.plan.assumptions.append(note)
        return found

    def _sides_to_swap(self) -> list[Relation]:
        known = {p.object for p in self.state.old_placements}
        return [r for r in self.plan.relations if r.kind == "opposite_side_of" and {r.subject, r.target} <= known]

    def _supports(self, name: str) -> set[str]:
        """Everything below an object: for a mug on a table, the table and the base."""
        out: set[str] = set()
        parent = self.plan.parent(name)
        while parent and parent != BASE:
            out.add(parent)
            parent = self.plan.parent(parent)
        return out

    def _add_relation(self, r: Relation, known: set[str]) -> None:
        same = any(r.subject == x.subject and r.target == x.target for x in self.plan.relations)
        if r.kind == "not_touching" and not same and r.subject in known and r.target in known:
            self.plan.relations.append(r)

    def world(self, meshes: dict[str, trimesh.Trimesh]) -> dict[str, trimesh.Trimesh]:
        out = {BASE: meshes[BASE]} if BASE in meshes else {}
        for p in self.state.placements:
            out[p.object] = placed(meshes[p.object], p.x, p.y, p.z, p.rotation_deg)
        return out

    def _draw(self, scene: trimesh.Trimesh, world: dict[str, trimesh.Trimesh]) -> None:
        assert self.state.scene
        hollow = [o.name for o in self.plan.objects if o.cavity_mm or re.search(r"\bhollow\b", o.description.lower())]
        images = all_views(scene, world, [h for h in hollow if h in world])
        for view, png in images.items():
            name = f"scene_{self.state.scene_version:02d}_{safe_name(view)}.png"
            write_bytes_safely(inside(self.folder, "images", name), png)
            self.state.scene.images.append(name)

    def images(self) -> dict[str, bytes]:
        assert self.state.scene
        out = {}
        for name in self.state.scene.images:
            view = re.sub(r"^scene_\d+_|\.png$", "", name)
            out[view] = inside(self.folder, "images", name).read_bytes()
        return out

    def images_of(self, name: str) -> dict[str, bytes]:
        """Pictures of one object alone, for the modeller that has to correct it."""
        mesh = self.store.get(self.state.builds[name].file_hash)
        views = all_views(mesh, {name: mesh}, [])
        return {f"your object, {view.replace('_', ' ')}": png for view, png in views.items()}

    def labels(self) -> str:
        return legend(([BASE] if self.plan.base else []) + [p.object for p in self.state.placements])

    # Audit and finish -----------------------------------------------------------------------------------------

    def compare_with_prompt(self, audit: AuditList) -> str:
        state = self.state
        in_scene = [p.object for p in state.scene.placements] if state.scene else self.plan.names()
        state.audit = audit
        state.audit_problems = coverage_problems(
            audit, self.plan, in_scene, f"{state.request} {state.edit_request or ''}"
        )
        for size in unmeasured_sizes(audit, self.plan, f"{state.request} {state.edit_request or ''}"):
            note = f"The size {size:g} mm was given to the modeller, but no check measures it."
            if note not in self.plan.assumptions:
                self.plan.assumptions.append(note)
        state.audit_version = state.scene_version if state.scene else 0
        return "audit found: " + "; ".join(state.audit_problems) if state.audit_problems else "audit passed"

    def salvage(self) -> None:
        """If a limit is reached before the first scene exists, assemble whatever is ready."""
        state = self.state
        if state.best or state.plan is None:
            return
        full = state.plan
        built = {n for n, b in state.builds.items() if b.status == "built"}
        keep = [o for o in full.objects if o.name in built and (o.support or o.inside or BASE) in built | {BASE}]
        if not keep:
            return
        data = full.model_dump()
        names = {o.name for o in keep}
        data["objects"] = [o for o in data["objects"] if o["name"] in names]
        data["relations"] = [r for r in data["relations"] if {r["subject"], r["target"]} <= names | {BASE}]
        state.plan = ScenePlan.model_validate(data)
        try:
            self.assemble(None)
        finally:
            state.plan = full
        if state.best:
            state.best.checks += [
                CheckResult(check="built", applied_to=n, passed=False, measured="not built", limit="built")
                for n in full.names()
                if n not in names
            ]


def _mirrored(item: Placement, around: Placement, axis: int) -> PositionHint:
    """The same distance on the other side."""
    dx, dy = item.x - around.x, item.y - around.y
    x, y = (around.x - dx, item.y) if axis == 0 else (item.x, around.y - dy)
    return PositionHint(object=item.object, x=x, y=y, rotation_deg=item.rotation_deg)
