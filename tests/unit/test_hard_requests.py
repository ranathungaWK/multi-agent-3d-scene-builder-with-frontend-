"""Bugs that difficult prompts revealed: copies, thin walls, wrong shapes, sealed hollows, repeated bad choices."""

import json

import manifold3d as m
import pytest

import shapes as s
from fakes import FakeSandbox, FakeTeam, plan_text
from full_runs.test_full_runs import CUBE_PROMPT, cube_team, go
from scene_builder.agents.supervisor import choose_next
from scene_builder.checks.basic_shape import check_basic_shape
from scene_builder.checks.printable import thinnest_wall
from scene_builder.checks.prompt_coverage import coverage_problems
from scene_builder.checks.run_all_checks import check_object
from scene_builder.contracts.agent_messages import AuditList, PlanEdit
from scene_builder.contracts.run_state import RunState
from scene_builder.contracts.scene_plan import ScenePlan
from scene_builder.geometry.conflict_finder import resolve
from scene_builder.geometry.meshes import signed_volume, without_hidden_hollows
from scene_builder.geometry.placement import PlacementProblem, solve
from scene_builder.orchestration.workshop import Workshop


def plan(**data) -> ScenePlan:
    return ScenePlan.model_validate_json(plan_text(**data))


def audit(*items, sizes=()):
    return AuditList.model_validate({"items": [{"item": i, "count": n} for i, n in items], "sizes_mm": list(sizes)})


def test_copies_are_written_out_and_a_huge_number_is_reported():
    few = resolve(plan(objects=[s.item("ball", 8, 8, 8, copies=12)]))
    assert len(few.objects) == 12 and len({o.build_key() for o in few.objects}) == 1 and not few.conflicts
    many = resolve(plan(objects=[s.item("ball", 8, 8, 8, copies=100), s.item("box", 9, 9, 9)]))
    assert len(many.objects) == 40 and many.conflicts[0].original_numbers == [100]
    assert not coverage_problems(audit(("ball", 100), ("box", 1)), many, many.names(), "100 balls and a box")
    assert resolve(many).names() == many.names()


def test_a_wall_too_thin_to_print_is_made_thicker_and_reported():
    fixed = resolve(plan(objects=[s.item("wall", 100, 0.4, 50, stated_axes=["x", "y", "z"])]))
    assert fixed.get("wall").size_mm.y == 1.2 and fixed.conflicts[0].original_numbers == [0.4]
    assert not coverage_problems(audit(("wall", 1), sizes=[100, 50, 0.4]), fixed, ["wall"], "a wall")


def test_holes_in_three_directions_count_as_three():
    holes = [{"kind": "hole", "axis": a, "diameter": 8} for a in "xyz"]
    cube = plan(objects=[s.item("cube", 40, 40, 40, features=holes)])
    asked = AuditList.model_validate(
        {"items": [{"item": "cube", "count": 1}, {"item": "hole", "count": 3, "is_part_of_another_item": True}]}
    )
    assert not coverage_problems(asked, cube, ["cube"], "a cube with three holes")
    asked.items[1].count = 2
    assert "but cube has 3" in coverage_problems(asked, cube, ["cube"], "a cube with two holes")[0]


def test_things_stand_on_a_tray_that_covers_the_whole_ground():
    tray, glass = s.item("tray", 120, 120, 8), s.item("glass", 30, 30, 60)
    ground = {"width": 120, "depth": 120}
    assert resolve(plan(base=ground, objects=[glass, tray])).get("glass").support == "tray"
    beside = [{"subject": "glass", "kind": "beside", "target": "tray"}]
    apart = resolve(plan(base=ground, objects=[glass, tray], relations=beside))
    assert apart.get("glass").support is None and apart.base and apart.base.width > 150
    assert resolve(plan(base={**ground, "stated": True}, objects=[glass, tray])).get("glass").support is None


def test_nothing_can_be_inside_a_flat_base():
    fixed = resolve(plan(base={"width": 90, "depth": 90}, objects=[s.item("ball", 8, 8, 8, inside="base")]))
    assert fixed.get("ball").inside is None


@pytest.mark.parametrize("name, mesh, good", [
    ("ball", s.ball(20), True), ("ball_2", s.mesh(s.box(20, 20, 20)), False),
    ("cube", s.cube_with_hole(20, 10), True), ("cube", s.ball(20), False), ("football_table", s.ball(20), None),
])  # fmt: skip
def test_a_ball_is_round_and_a_cube_is_not(name, mesh, good):
    results = check_basic_shape(mesh, s.item(name, 20, 20, 20))
    assert [r.passed for r in results] == ([] if good is None else [good])


def test_hidden_hollows_are_filled_and_nothing_else_changes():
    box = s.closed_box(40, 1.2)
    solid, filled = without_hidden_hollows(box)
    assert filled == 1 and solid.body_count == 1 and signed_volume(solid) == pytest.approx(64000, rel=1e-6)
    open_mesh = s.cube_with_hole()
    assert without_hidden_hollows(open_mesh) == (open_mesh, 0)


@pytest.mark.parametrize("text, surfaces", [("a plain box", 1), ("a hollow box", 2)])
def test_a_hollow_stays_only_if_it_was_asked_for(tmp_path, text, surfaces):
    planned = plan_text(objects=[s.item("box", 40, 40, 40, description=text)])
    asked = json.dumps({"items": [{"item": "box", "count": 1}], "sizes_mm": []})
    team = FakeTeam(planner=planned, cad_modeller="closed_box", prompt_auditor=asked)
    _, state, folder = go(tmp_path, text, team)
    import trimesh

    assert trimesh.load_mesh(folder / "scene.stl").body_count == surfaces


def test_after_a_refusal_only_possible_agents_are_offered():
    seen = []

    class Client:
        def ask(self, request):
            seen.append(request)
            return type("Reply", (), {"text": '{"next_agent": "planner", "target": null, "reason": "x"}'})()

    facts = {"possible_now": [{"next_agent": "planner"}, {"next_agent": "prompt_auditor"}]}
    assert choose_next(Client(), "m", "a cat", facts, "finish() cannot work now").next_agent == "planner"
    assert "assembler" not in json.dumps(seen[0].schema["properties"]["next_agent"])


def test_the_supervisor_never_reads_about_an_injected_fault(tmp_path):
    team = cube_team()
    _, state, _ = go(tmp_path, CUBE_PROMPT, team, fault="tear")
    assert any("injected fault" in x.outcome for x in state.steps)
    assert not any("injected" in r.text for r in team.requests)


@pytest.mark.parametrize("axis_of_bore, good", [("z", True), ("x", False)])
def test_an_upright_pipe_is_open_from_above(axis_of_bore, good):
    bore = {"kind": "opening", "axis": "z", "diameter": 14}
    pipe = resolve(plan(objects=[s.item("pipe", 20, 20, 60, features=[bore])])).get("pipe")
    drill = m.Manifold.cylinder(90, 7, 7, 96, True)
    body = m.Manifold.cylinder(60, 10, 10, 96, True) - (drill if axis_of_bore == "z" else drill.rotate((0, 90, 0)))
    results = [r for r in check_object(s.mesh(body), pipe) if r.check == "through_holes"]
    assert results and all(r.passed for r in results) == good


def test_something_can_balance_on_a_ball():
    scene = plan(objects=[s.item("ball", 40, 40, 40), s.item("box", 30, 30, 10, support="ball")])
    meshes = {"ball": s.ball(40), "box": s.mesh(s.box(30, 30, 10))}
    box = next(p for p in solve(scene, meshes, []) if p.object == "box")
    assert abs(box.x) < 0.5 and abs(box.y) < 0.5 and box.z == pytest.approx(39.9, abs=0.05)


def test_the_size_of_a_detail_may_stand_in_the_description():
    said = "a cube with a 20 mm sphere cut out of each corner"
    cube = plan(objects=[s.item("cube", 50, 50, 50, description=said)])
    assert not coverage_problems(audit(("cube", 1), sizes=[50, 20]), cube, ["cube"], said)
    assert coverage_problems(audit(("cube", 1), sizes=[50, 21]), cube, ["cube"], said)


def test_a_solid_cone_is_not_too_thin_but_a_thin_shell_is():
    cone = m.Manifold.cylinder(10, 25, 3, 96)
    assert thinnest_wall(s.mesh(cone)) > 1.2
    assert thinnest_wall(s.mesh(cone - cone.translate((0, 0, -0.8)))) < 1.2


def test_the_table_moves_too_if_there_is_no_room_on_its_other_side(tmp_path):
    objects = [s.item("table", 60, 60, 40), s.item("mug", 10, 10, 10, support="table"), s.item("lamp", 12, 12, 50)]
    places = [{"object": "table", "x": 25, "y": 0}, {"object": "lamp", "x": -40, "y": 0}]
    names = ("table", "mug", "lamp")
    team = FakeTeam(
        planner=plan_text(base={"width": 120, "depth": 80, "stated": True}, objects=objects),
        planner_edit=json.dumps({"moves": [{"object": "lamp", "kind": "opposite_side_of", "target": "table"}]}),
        assembler=json.dumps({"reason": "", "positions": places}),
        cad_modeller=lambda r: next(n for n in names if f"Object: {n}" in r.text),
        prompt_auditor=json.dumps({"items": [{"item": n, "count": 1} for n in names], "sizes_mm": []}),
    )
    go(tmp_path, "a table, a mug on it and a lamp", team, name="old")
    summary, state, _ = go(tmp_path, "move the lamp to the other side of the table", team, name="new", edit_of="old")
    assert summary["all_checks_passed"], summary["still_failing"]
    at = {p.object: p.x for p in state.placements}
    assert at["lamp"] > at["table"] and abs(at["mug"] - at["table"]) < 25
    assert any("Also moved" in a for a in state.plan.assumptions)


@pytest.mark.parametrize("width, fits", [(30, True), (60, False)])
def test_a_larger_cube_can_stand_on_a_smaller_one(width, fits):
    scene = plan(objects=[s.item("low", 20, 20, 20), s.item("high", width, width, 30, support="low")])
    meshes = {"low": s.mesh(s.box(20, 20, 20)), "high": s.mesh(s.box(width, width, 30))}
    if not fits:
        with pytest.raises(PlacementProblem, match="too large"):
            solve(scene, meshes, [])
        return
    high = next(p for p in solve(scene, meshes, []) if p.object == "high")
    assert high.z == pytest.approx(19.9, abs=0.01) and abs(high.x) < 0.5


def test_three_cubes_of_different_size_are_not_one_cube():
    said = "A 30 mm cube on top of a 20 mm cube on top of a 40 mm cube"
    asked = audit(("cube", 1), ("cube", 1), ("cube", 1), sizes=[30, 20, 40])
    cubes = [s.item(f"cube_{n}", n, n, n, group="cube", description=f"measuring {n} mm") for n in (20, 30, 40)]
    names = ["cube_20", "cube_30", "cube_40"]
    assert not coverage_problems(asked, plan(objects=cubes), names, said)
    for cube in cubes:  # The descriptions still say 20 and 30 mm, but the planned sizes are wrong.
        cube.size_mm.x = cube.size_mm.y = cube.size_mm.z = 40
    assert len(coverage_problems(asked, plan(objects=cubes), names, said)) == 2


def test_an_added_object_keeps_its_own_stated_size(tmp_path):
    state = RunState(prompt="cubes", plan=plan(objects=[s.item("cube_1", 40, 40, 40)]))
    shop = Workshop(tmp_path, state, FakeSandbox())
    small = s.item("cube_2", 20, 20, 20, stated_axes=["x", "y", "z"])
    shop.change_plan(PlanEdit(add=[small, s.item("cube_3", 9, 9, 9)]))
    assert [o.size_mm.x for o in shop.plan.objects] == [40, 20, 40]


def test_a_contradiction_is_explained_once():
    vague = {"problem": "impossible", "change": "kept", "original_numbers": [50, 40], "objects": ["ball", "box"]}
    ball, box = (s.item(n, z, z, z, stated_axes=["x"]) for n, z in (("ball", 50), ("box", 40)))
    ball.inside = "box"
    assert [c.change for c in resolve(plan(objects=[ball, box], conflicts=[vague])).conflicts] == [
        "ball was reduced from 50 mm to 37.4 mm (25.2% smaller)."
    ]


def test_the_real_reason_is_given_when_something_does_not_fit(tmp_path):
    objects = [s.item("low", 20, 20, 20), s.item("high", 60, 60, 30, support="low")]
    shop = Workshop(tmp_path, RunState(prompt="boxes", plan=plan(objects=objects)), FakeSandbox())
    shop.set_plan(shop.plan)
    for name, width in (("low", 20), ("high", 60)):
        shop._finish_build(name, "", s.mesh(s.box(width, width, 20 if name == "low" else 30)))
    assert "high (60.0 x 60.0 mm) is too large for low" in shop.assemble(None)


@pytest.mark.parametrize("frame, extra, good", [(True, False, True), (False, True, False)])
def test_gaps_between_legs_are_not_drilled_holes(frame, extra, good):
    table = s.box(60, 40, 4).translate((0, 0, 28)) - m.Manifold.cylinder(90, 3, 3, 48, True)
    for x in (-28, 28):
        for y in (-18, 18):
            table += s.box(4, 4, 28).translate((x, y, 13))
    for y in (-18, 18):
        table += s.box(60, 4, 4).translate((0, y, 5))
    block = s.box(60, 40, 30) - m.Manifold.cylinder(90, 3, 3, 48, True)
    block -= m.Manifold.cylinder(90, 3, 3, 48, True).rotate((0, 90, 0)).translate((0, 10, 9))
    drilled = s.item("thing", 60, 40, 30, features=[{"kind": "hole", "axis": "z", "diameter": 6}])
    results = check_object(s.mesh(table if frame else block), drilled)
    assert next(r for r in results if r.check == "through_holes").passed == good


def test_a_bench_beside_the_table_does_not_stand_on_it():
    things = [s.item("table", 80, 40, 35), s.item("bench", 70, 15, 20, support="table")]
    rule = {"subject": "bench", "kind": "in_front_of", "target": "table"}
    assert resolve(plan(objects=things)).get("bench").support == "table"
    assert resolve(plan(objects=things, relations=[rule])).get("bench").support is None


def test_a_hollow_log_is_never_built_from_blobs():
    log = s.item("log", 60, 25, 25, method="organic", features=[{"kind": "opening", "axis": "x"}])
    assert resolve(plan(objects=[log, s.item("cat", 20, 30, 40, method="organic")])).get("log").method == "cad"
    assert resolve(plan(objects=[log, s.item("cat", 20, 30, 40, method="organic")])).get("cat").method == "organic"
