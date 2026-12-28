"""An edit that adds an object to a nearly full base: it must become smaller, never disappear."""

import json

import pytest

import shapes as s
from fakes import FakeTeam, plan_text
from full_runs.test_full_runs import go
from scene_builder.contracts.scene_plan import Base, Placement, ScenePlan
from scene_builder.geometry.meshes import base_plate
from scene_builder.geometry.placement import PlacementProblem, solve

PLAN = plan_text(
    base={"width": 40, "depth": 40, "stated": True}, objects=[s.item("cube", 20, 20, 20, stated_axes=["x", "y", "z"])]
)
FLOWER = {
    "blend_mm": 1,
    "blobs": [
        {"part": "stem", "shape": "capsule", "start": [0, 0, 0], "end": [0, 0, 20], "start_radius": 2},
        {"part": "head", "shape": "ellipsoid", "center": [0, 0, 22], "radii": [5, 5, 4]},
    ],
}


def test_the_message_names_a_size_that_really_fits():
    def scene(size):
        plan = ScenePlan(base=Base(width=40, depth=40), objects=[s.item("cube", 20, 20, 20), s.item("flower", *size)])
        meshes = {"base": base_plate(40, 40, 3), "cube": s.mesh(s.box(20, 20, 20)), "flower": s.mesh(s.box(*size))}
        return solve(plan, meshes, [], {"cube": Placement(object="cube", x=0, y=0, z=2.9, rotation_deg=0)})

    with pytest.raises(PlacementProblem, match="fits if it is made smaller") as error:
        scene((15, 15, 30))
    numbers = str(error.value).split("made smaller: ")[1].split(" mm")[0]
    size = [float(n) for n in numbers.split(" x ")]
    assert size[0] >= 7 and len(scene(size)) == 2


def test_a_flower_that_does_not_fit_is_made_smaller_and_not_deleted(tmp_path):
    cube = [{"item": "cube", "count": 1}]
    team = FakeTeam(planner=PLAN, cad_modeller="plain_cube", prompt_auditor=json.dumps({"items": cube, "sizes_mm": []}))
    go(tmp_path, "a 20 mm cube on a 40 x 40 mm base", team, name="first")
    repairs = []

    def planner_edit(request):
        repairs.append(request.text)
        if len(repairs) == 1:
            return json.dumps({"add": [json.loads(s.item("flower", 15, 15, 30, method="organic").model_dump_json())]})
        if len(repairs) == 2:
            return json.dumps({"remove": ["flower"]})
        size = request.text.split("made smaller: ")[1].split(" mm")[0].split(" x ")
        new = dict(zip("xyz", map(float, size), strict=True))
        return json.dumps({"changes": [{"object": "flower", "new_size_mm": new}]})

    wanted = json.dumps({"items": [*cube, {"item": "flower", "count": 1}], "sizes_mm": []})
    team = FakeTeam(planner_edit=planner_edit, organic_modeller=json.dumps(FLOWER), prompt_auditor=wanted)
    summary, state, _ = go(tmp_path, "add a flower beside the box", team, "second", edit_of="first")
    assert summary["all_checks_passed"], summary["still_failing"]
    assert {p.object for p in state.best.placements} >= {"cube", "flower"}
    assert all("add a flower" in text for text in repairs)
    assert "may not be removed" in repairs[2]
