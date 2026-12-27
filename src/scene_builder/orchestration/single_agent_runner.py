"""One model with all the tools and no supervisor. Used only for the comparison."""

from __future__ import annotations

import json
import time
from typing import Literal

from ..agents.common import BadReply, instructions, parse, short, wrap_prompt
from ..contracts.agent_messages import Layout, OrganicShape, strict_schema
from ..contracts.check_results import failed
from ..contracts.run_state import RunState, StepRecord
from ..contracts.scene_plan import ScenePlan, Strict
from ..model_client.client_interface import ModelError, ModelRequest
from ..model_client.spending import LimitReached
from .run_controller import RunController
from .run_limits import limit_reached


class SingleAction(Strict):
    reason: str
    action: Literal["plan", "build_cad", "build_organic", "assemble", "look", "finish"]
    target: str | None = None
    plan: ScenePlan | None = None
    code: str | None = None
    shape: OrganicShape | None = None
    layout: Layout | None = None


class SingleAgentRunner(RunController):
    """Reuses saving, limits and tools from the full system, but one model decides and does everything."""

    history: list[dict]
    failures: int

    def run(self) -> RunState:
        self.history, self.failures = [], 0
        self.system = (
            instructions("single_agent")
            .replace("{PLANNER}", instructions("planner"))
            .replace("{CAD}", instructions("cad_modeller"))
            .replace("{ORGANIC}", instructions("organic_modeller"))
            .replace("{ASSEMBLER}", instructions("assembler"))
        )
        images: dict[str, bytes] = {}
        try:
            self.read()
            message = f"{wrap_prompt(self.state.request)}\n\nStart with the plan."
            while not self.state.finished:
                stop = limit_reached(self.state, self.limits)
                if stop:
                    self.end(stop)
                    break
                message, images = self._turn(message, images)
        except LimitReached as reached:
            self.end(str(reached))
        except ModelError:
            self._count()
            self.journal.save(self.state, "model error")
            raise
        self._count()
        self.journal.save(self.state, "end")
        return self.state

    def _turn(self, message: str, images: dict[str, bytes]) -> tuple[str, dict[str, bytes]]:
        started = time.monotonic()
        request = ModelRequest(
            agent="single_agent", model=self.models.making, system=self.system, text=message, images=images,
            reason="next step", schema=strict_schema(SingleAction), max_output=5000, history=self.history[-14:],
            temperature=min(0.9, 0.3 + 0.15 * self.failures),  # As in the full system.
        )  # fmt: skip
        reply = self.client.ask(request)
        self.history += [{"role": "user", "content": message}, {"role": "assistant", "content": reply.text}]
        images = {}
        self.failures += 1
        try:
            action = parse(SingleAction, reply.text)
            result, images = self._do(action)
            if " failed: " not in result:
                self.failures = 0
        except (ValueError, KeyError, BadReply) as error:
            action, result = None, f"That did not work: {short(error)}"
        name, target = (action.action, action.target) if action else ("invalid", None)
        self.state.steps.append(
            StepRecord(step=len(self.state.steps) + 1, agent=f"single:{name}", target=target,
                       reason=action.reason if action else "", outcome=result[:500])
        )  # fmt: skip
        self.say(f"Step {len(self.state.steps):>2}  {name} {target or ''}  | {result[:140]}")
        self.state.seconds += time.monotonic() - started
        self._count()
        self.journal.save(self.state, name)
        builds = {n: b.status for n, b in self.state.builds.items()}
        return f"Result: {result}\nObjects: {json.dumps(builds)}\nChoose the next action.", images

    def _do(self, a: SingleAction) -> tuple[str, dict[str, bytes]]:
        state = self.state
        if a.action == "plan":
            if a.plan is None:
                raise ValueError("`plan` is missing")
            state.revision_rounds += state.plan is not None
            return self.shop.set_plan(a.plan), {}
        if state.plan is None:
            raise ValueError("make a plan first")
        if a.action in ("build_cad", "build_organic"):
            if a.target not in state.builds:
                raise ValueError(f"unknown target '{a.target}'")
            state.revision_rounds += state.builds[a.target].attempts > 0
            if a.action == "build_cad":
                if not a.code:
                    raise ValueError("`code` is missing")
                result = self.shop.build_cad(a.target, a.code)
            else:
                if a.shape is None:
                    raise ValueError("`shape` is missing")
                result = self.shop.build_organic(a.target, a.shape)
            return f"{result}\n{state.builds[a.target].error}".strip(), {}
        if a.action == "assemble":
            waiting = [n for n, b in state.builds.items() if b.status != "built"]
            if waiting:
                raise ValueError(f"not built yet: {', '.join(waiting)}")
            state.revision_rounds += state.scene is not None
            return f"{self.shop.assemble(a.layout)}\n{state.problem}".strip(), {}
        if state.scene is None:
            raise ValueError("assemble the scene first")
        if a.action == "look":
            return f"Images of the scene. Colours are labels: {self.shop.labels()}", self.shop.images()
        if failed(state.scene.checks):
            raise ValueError(f"cannot finish, checks fail: {state.problem}")
        state.finished, state.stop_reason = True, "all checks passed"
        return "finished", {}
