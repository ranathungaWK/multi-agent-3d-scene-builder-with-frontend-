"""A pretend AI team and a pretend sandbox, so whole runs can be tested offline and fast."""

from __future__ import annotations

import json

import manifold3d as m

import shapes as s
from scene_builder.contracts.scene_plan import ScenePlan
from scene_builder.geometry.stl_files import stl_bytes
from scene_builder.model_client.client_interface import ModelReply
from scene_builder.sandbox.sandbox_interface import CodeFailed

SHAPES = {
    "holed_cube": lambda: s.cube_with_hole(),
    "other_holed_cube": lambda: s.cube_with_hole(hole=10.2),
    "plain_cube": lambda: s.mesh(s.box(20, 20, 20)),
    "table": lambda: s.mesh(m.Manifold.cylinder(4, 30, 30, 96).translate((0, 0, 36)) + m.Manifold.cylinder(37, 6, 6)),
    "mug": lambda: s.mesh(m.Manifold.cylinder(10, 5, 5, 48) - m.Manifold.cylinder(10, 3, 3, 48).translate((0, 0, 2))),
    "sofa": lambda: s.mesh(s.box(60, 25, 25)),
    "lamp": lambda: s.mesh(s.box(12, 12, 50)),
    "closed_box": lambda: s.closed_box(40, 1.2),
    "ball": lambda: s.ball(37.4),
    "shelf": lambda: s.bookshelf(4, 40, 12, 60),
    "tall_shelf": lambda: s.bookshelf(4, 40, 12, 70),
}


class FakeSandbox:
    name = "fake"

    def run(self, code: str, seconds: float = 60) -> bytes:
        if code not in SHAPES:
            raise CodeFailed(f"NameError at line 1: {code[:40]}")
        return stl_bytes(SHAPES[code]())


MUSHROOM = json.dumps(
    {"blend_mm": 1, "blobs": [
        {"part": "stem", "shape": "capsule", "start": [0, 0, 1], "end": [0, 0, 9], "start_radius": 3},
        {"part": "cap", "shape": "ellipsoid", "center": [0, 0, 11], "radii": [7, 7, 4]}]}
)  # fmt: skip


def plan_text(**data) -> str:
    objects = [o.model_dump() for o in data.pop("objects")]
    return ScenePlan.model_validate({"objects": objects, **data}).model_dump_json()


class FakeTeam:
    """Each agent is a function or a list of replies. The supervisor picks from what is possible."""

    def __init__(self, order=(), **agents) -> None:
        self.agents, self.order, self.requests = agents, list(order), []

    def ask(self, request):
        self.requests.append(request)
        reply = self.agents.get(request.agent)
        if request.agent == "supervisor" and reply is None:
            text = self._choose(request.text)
        elif callable(reply):
            text = reply(request)
        elif isinstance(reply, list):
            text = reply.pop(0) if len(reply) > 1 else reply[0]
        elif reply is None:
            text = {
                "assembler": '{"reason": "", "positions": []}',
                "visual_critic": "{}",
                "request_reader": '{"kind": "scene"}',
            }[request.agent]
        else:
            text = reply
        return ModelReply(text, request.model)

    def _choose(self, text: str) -> str:
        state = json.loads(text[text.index("{", text.index("State of the run:")) : text.rindex("}") + 1])
        options = state["possible_now"]
        ranked = sorted(
            options, key=lambda o: self.order.index(o["next_agent"]) if o["next_agent"] in self.order else 99
        )
        best = ranked[0]
        return json.dumps({"reason": best["why_possible"], "next_agent": best["next_agent"], "target": best["target"]})

    def count(self, agent: str) -> int:
        return sum(r.agent == agent for r in self.requests)
