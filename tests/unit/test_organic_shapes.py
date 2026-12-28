"""The shape tools for animals and plants: rings, mirrored parts, bends, pointed tips and the worked examples."""

import json

import numpy as np
import pytest

from scene_builder.agents.common import instructions
from scene_builder.contracts.agent_messages import OrganicShape, strict_schema
from scene_builder.contracts.scene_plan import Size
from scene_builder.geometry.joining import closed_after_rounding
from scene_builder.geometry.organic_mesher import build_organic

EXAMPLES = [line for line in instructions("organic_modeller").splitlines() if line.startswith('{"')]
BALL = {"part": "body", "shape": "ellipsoid", "center": [0, 0, 10], "radii": [10, 10, 10]}


def build(*blobs, size=(30, 30, 30), blend=0.5):
    return build_organic(
        OrganicShape.model_validate({"blend_mm": blend, "blobs": blobs}),
        Size(**dict(zip("xyz", size, strict=True))),
        ["z"],
    )


@pytest.mark.parametrize("example", EXAMPLES)
def test_every_worked_example_builds_one_closed_body(example):
    mesh = build_organic(OrganicShape.model_validate_json(example), Size(x=40, y=40, z=60), ["z"])
    assert mesh.is_watertight and mesh.body_count == 1 and 15_000 < len(mesh.faces) < 100_000
    assert closed_after_rounding(mesh)


def test_there_are_worked_examples():
    assert len(EXAMPLES) == 6


def test_a_ring_is_even_and_a_mirrored_part_is_on_both_sides():
    arm = {"part": "arm", "shape": "capsule", "start": [8, 0, 10], "end": [16, 0, 10], "start_radius": 2}
    ring = build(BALL, arm | {"ring": 4}, size=(36, 36, 20))
    assert np.allclose(ring.center_mass[:2], 0, atol=0.1)
    assert ring.extents[0] == pytest.approx(ring.extents[1], rel=0.02)
    both, one = (build(BALL, arm | {"mirror": side}, size=(32, 20, 20)) for side in (True, False))
    assert abs(both.center_mass[0]) < 0.1 < 0.5 < abs(one.center_mass[0])


def test_the_examples_write_the_fields_in_the_order_that_the_reply_format_demands():
    """A model that has written `via` cannot go back and write `end`, so a wrong order breaks every bent part."""
    schema = strict_schema(OrganicShape)["$defs"]["Blob"]
    order = list(schema["properties"])
    assert schema["required"] == ["part", "shape"]
    for example in EXAMPLES:
        for blob in json.loads(example)["blobs"]:
            assert [order.index(key) for key in blob] == sorted(order.index(key) for key in blob), blob["part"]


def test_mirroring_a_part_in_the_middle_does_not_make_it_fatter():
    assert np.allclose(build(BALL).extents, build(BALL | {"mirror": True}).extents)


def test_a_rod_bends_through_its_middle_point_and_can_end_in_a_tip():
    rod = {"part": "tail", "shape": "capsule", "start": [0, 0, 0], "end": [0, 0, 30], "start_radius": 3}
    bent = build(rod | {"via": [12, 0, 15]}, size=(18, 6, 36))
    assert bent.extents[0] > 2.5 * build(rod, size=(6, 6, 36)).extents[0]
    tip = build(rod | {"end_radius": 0}, size=(6, 6, 33))
    top = tip.vertices[tip.vertices[:, 2] > tip.bounds[1][2] - 2]
    assert np.ptp(top[:, 0]) < 2


def test_too_many_copies_are_refused():
    leaf = BALL | {"ring": 24, "mirror": True, "center": [12, 0, 10]}
    with pytest.raises(ValueError, match="too many"):
        build(*[leaf] * 6)


def test_an_animal_planned_sideways_is_turned_instead_of_failing():
    """The planner once gave a dinosaur 70 mm from left to right, but animals are modelled facing the front."""
    shape = OrganicShape.model_validate_json(EXAMPLES[2])
    mesh = build_organic(shape, Size(x=70, y=22, z=45), ["x"])
    assert mesh.extents[0] == pytest.approx(70, abs=0.5) and mesh.extents[1] < 30
