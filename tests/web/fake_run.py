"""The normal command line program, but with a pretend AI team and sandbox. Used by the tests of the web app."""

import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))

import shapes as s  # noqa: E402
from fakes import FakeSandbox, FakeTeam, plan_text  # noqa: E402
from scene_builder import main as program  # noqa: E402

HOLE = {"kind": "hole", "axis": "z", "diameter": 10}
CUBE = plan_text(
    base={"width": 40, "depth": 40, "stated": True},
    objects=[s.item("cube", 20, 20, 20, stated_axes=["x", "y", "z"], features=[HOLE])],
    assumptions=["<img src=x onerror=alert(1)> is only text"],
)
CUBE_ITEMS = [{"item": "cube", "count": 1}, {"item": "base", "count": 1}]
ROOM = plan_text(
    base={"width": 150, "depth": 120, "stated": True},
    objects=[s.item("sofa", 60, 25, 25), s.item("lamp", 12, 12, 50),
             s.item("bookshelf", 40, 12, 60, features=[{"kind": "shelves", "count": 4}])],
)  # fmt: skip
ROOM_ITEMS = [{"item": n, "count": 1} for n in ("sofa", "lamp", "bookshelf")]
EDIT = {
    "changes": [{"object": "bookshelf", "new_size_mm": {"x": 40, "y": 12, "z": 70}, "changed_axes": ["z"]}],
    "moves": [{"object": "lamp", "kind": "opposite_side_of", "target": "sofa"}],
}
PLACES = [{"object": "sofa", "x": 0, "y": 30}, {"object": "lamp", "x": 50, "y": 30}]


def model_cad(request):
    if "Object: bookshelf" in request.text:
        return "tall_shelf" if "z = 70" in request.text else "shelf"
    return "sofa" if "Object: sofa" in request.text else "lamp"


class SlowTracedTeam:
    """Waits a little before every answer, so stopping can be tested, and writes the trace like the real client."""

    def __init__(self, spending, trace, fail_first=0):
        self.trace, self.wait = trace, float(os.environ.get("FAKE_DELAY", "0"))
        self.cube = FakeTeam(planner=CUBE, cad_modeller="holed_cube", prompt_auditor=_audit(CUBE_ITEMS, [20, 10, 40]))
        asks = "capital" in " ".join(sys.argv)
        self.cube.agents["request_reader"] = json.dumps(
            {"kind": "question" if asks else "scene", "message": "This program only builds 3D scenes. Try: a red mug."}
        )
        self.room = FakeTeam(
            planner=ROOM, planner_edit=json.dumps(EDIT), cad_modeller=model_cad,
            assembler=json.dumps({"reason": "", "positions": PLACES}), prompt_auditor=_audit(ROOM_ITEMS, [150, 120]),
        )  # fmt: skip

    def ask(self, request):
        time.sleep(self.wait)
        reply = (self.room if "sofa" in " ".join(sys.argv) + request.text else self.cube).ask(request)
        self.trace({"agent": request.agent, "model": request.model, "reason": request.reason or "test", "reply": "",
                    "result": "ok", "tokens_in": 10, "tokens_out": 5, "cost_usd": 0.00001, "seconds": 0.1})  # fmt: skip
        return reply


def _audit(items, sizes):
    return json.dumps({"items": items, "sizes_mm": sizes})


if __name__ == "__main__":
    program.require_key = lambda: "test"
    program.choose_sandbox = FakeSandbox
    program.OpenRouterClient = SlowTracedTeam
    sys.exit(program.main())
