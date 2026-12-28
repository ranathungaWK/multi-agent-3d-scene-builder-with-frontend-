"""The main loop of the full system: ask the supervisor, run the chosen agent, save, repeat."""

from __future__ import annotations

import time
from collections.abc import Callable

from ..agents.assembler import propose_layout
from ..agents.cad_modeller import write_code
from ..agents.common import BadReply
from ..agents.organic_modeller import describe_shape
from ..agents.planner import change_plan, make_plan
from ..agents.prompt_auditor import list_requirements
from ..agents.request_reader import read_request
from ..agents.supervisor import choose_next
from ..agents.visual_critic import inspect
from ..contracts.agent_messages import CriticReport, RoutingDecision
from ..contracts.check_results import failed
from ..contracts.run_state import RunState, StepRecord
from ..contracts.scene_plan import MOST_OBJECTS
from ..model_client.client_interface import ModelClient, ModelError
from ..model_client.spending import LimitReached, Spending
from ..settings import Settings
from ..storage.run_journal import RunJournal
from .routing_rules import possible, refusal, summary
from .run_limits import limit_reached
from .workshop import Workshop

Say = Callable[[str], None]


class RunController:
    def __init__(
        self,
        state: RunState,
        workshop: Workshop,
        client: ModelClient,
        journal: RunJournal,
        settings: Settings,
        spending: Spending | None = None,
        say: Say = print,
    ) -> None:
        self.state, self.shop, self.client, self.journal = state, workshop, client, journal
        self.settings, self.limits, self.models = settings, settings.limits, settings.models
        self.spending, self.say = spending, say

    def run(self) -> RunState:
        state = self.state
        try:
            self.read()
            while not state.finished:
                stop = limit_reached(state, self.limits)
                if stop:
                    self.end(stop)
                    break
                self.step()
        except LimitReached as reached:
            self.end(str(reached))
        except ModelError as error:
            self._count()
            self.journal.save(state, "model error")
            raise error
        self._count()
        self.journal.save(state, "end")
        return state

    def read(self) -> None:
        """Before any work: is there something to build at all? This is input checking, not routing."""
        state = self.state
        if state.request_read or state.finished:
            return
        found = read_request(
            self.client, self.models.routing, state.edit_text or state.prompt, state.request if state.edit_text else ""
        )
        state.request_read = True
        if found.kind != "scene":
            state.finished, state.answer, state.stop_reason = True, found.message, "the text does not describe a scene"
        elif found.english:
            self.say(f"Understood as: {found.english[:300]}")
            if state.edit_text:
                state.english_edit = found.english
            else:
                state.english_prompt = found.english
        self._count()
        self.journal.save(state, "read")

    def step(self) -> None:
        state, started = self.state, time.monotonic()
        if not possible(state, self.limits):
            self.end("nothing else can be tried")
            return
        decision = self._route()
        if decision is None:
            self.end("the supervisor made no usable choice")
            return
        record = StepRecord(
            step=len(state.steps) + 1, agent=decision.next_agent, target=decision.target, reason=decision.reason
        )
        self.say(f"Step {record.step:>2}  {decision.next_agent} {decision.target or ''}  | {decision.reason[:110]}")
        try:
            record.outcome = self._work(decision)
        except (BadReply, ValueError) as error:
            record.outcome = f"no result: {error}"[:500]
            if decision.next_agent in ("cad_modeller", "organic_modeller") and decision.target in state.builds:
                state.builds[str(decision.target)].attempts += 1
            elif decision.next_agent == "planner":
                state.planner_calls += 1 if state.plan else 0
                if state.problem and str(error) not in state.problem:  # The next try must know what was refused.
                    state.problem = f"{state.problem}\n{error}"[:1500]
        self.say(f"         {record.outcome[:200]}")
        state.steps.append(record)
        state.seconds += time.monotonic() - started
        self._count()
        self.journal.save(state, decision.next_agent)

    def _route(self) -> RoutingDecision | None:
        """Asks the supervisor. Impossible choices are refused and go back with the reason."""
        problem = ""
        for attempt in range(6):
            model = self.models.routing if attempt < 3 else self.models.backup
            facts = summary(self.state, self.limits)
            try:
                decision = choose_next(self.client, model, self._full_prompt(), facts, problem)
            except BadReply as error:
                problem = str(error)
                continue
            problem = refusal(self.state, decision, self.limits)
            if not problem:
                return decision
            self.say(f"         refused: {problem[:160]}")
        return None

    def _full_prompt(self) -> str:
        edit = self.state.edit_request
        return f"{self.state.request}\n\nEdit requested later: {edit}" if edit else self.state.request

    def _count(self) -> None:
        if self.spending:
            self.state.cost_usd, self.state.tokens = round(self.spending.spent_usd, 6), self.spending.tokens

    # One method per agent -------------------------------------------------------------------------------------

    def _work(self, d: RoutingDecision) -> str:
        if d.next_agent == "finish":
            self.state.finished, self.state.stop_reason = True, "all checks passed"
            return "finished"
        action = {
            "planner": self._plan, "cad_modeller": self._model, "organic_modeller": self._model,
            "assembler": self._assemble, "visual_critic": self._criticise, "prompt_auditor": self._audit,
        }[d.next_agent]  # fmt: skip
        return action(d)

    def _plan(self, d: RoutingDecision) -> str:
        state = self.state
        if state.plan is None:
            result = self.shop.set_plan(make_plan(self.client, self.models.routing, state.request, d.reason))
        else:
            first_edit = state.edit_text is not None and state.planner_calls == 0
            problems = list(state.audit_problems)
            problems += [f"{f.object}: {f.problem}. {f.suggestion}" for f in state.open_faults if f.action == "replan"]
            if state.scene is None and state.problem:
                problems.append(state.problem)
            problems += [
                f"{n} could not be built after {b.attempts} tries: {b.error[:300]}. Give it a simpler description."
                for n, b in state.builds.items() if b.status == "failed" and b.attempts >= self.limits.tries_per_object
            ]  # fmt: skip
            edit = change_plan(
                self.client, self.models.routing if state.planner_calls < 2 else self.models.making, state.request,
                state.plan, state.edit_request, "\n".join(problems), d.reason, repair=not first_edit,
            )  # fmt: skip
            if first_edit and not (edit.changes or edit.moves or edit.add or edit.remove):
                return self._nothing_to_change()
            result = self.shop.change_plan(edit)
            if not first_edit:
                state.revision_rounds += 1
        state.planner_calls += 1
        state.audit_problems, state.audit_version = [], -1
        state.open_faults = [f for f in state.open_faults if f.action != "replan"]
        state.problem, state.placement_failures = "", 0
        return result

    def _nothing_to_change(self) -> str:
        """ "Make the unicorn bigger" in a scene without a unicorn must not look like a success."""
        state = self.state
        things = ", ".join(n.replace("_", " ") for n in self.shop.plan.names())
        state.answer = (
            f"No change was found that fits this scene. It contains: {things}. "
            "Name one of these, and say what should be different, for example its size or position."
        )
        state.finished, state.stop_reason = True, "the edit does not change anything"
        return "nothing to change"

    def _model(self, d: RoutingDecision) -> str:
        state, name = self.state, str(d.target)
        item, build = self.shop.plan.get(name), state.builds[name]
        faults = [f for f in state.open_faults if f.object == name and f.action == "rebuild"]
        problem = "\n".join(f"{f.problem}. Suggestion: {f.suggestion}" for f in faults)
        if build.error:
            problem = f"{problem}\n{build.error}".strip()
        last = build.source or state.old_sources.get(name, "")
        if build.attempts or faults:
            state.revision_rounds += 1
        model = self.models.making if build.attempts < self.limits.tries_per_object else self.models.backup
        before = build.file_hash
        tries = build.attempts + 2 * build.critic_rounds
        images = self.shop.images_of(name) if faults else None  # The modeller sees what the critic complained about.
        others = [o.name for o in self.shop.plan.objects if o.group != item.group]
        if item.method == "cad":
            code = write_code(self.client, model, item, last, problem, d.reason, tries, images, others)
            result = self.shop.build_cad(name, code)
        else:
            shape = describe_shape(self.client, model, item, last, problem, d.reason, tries, images, others)
            result = self.shop.build_organic(name, shape)
        if faults:
            build.critic_rounds += 1
            if build.file_hash != before or build.critic_rounds >= self.limits.critic_rounds:
                state.open_faults = [f for f in state.open_faults if f not in faults]
                if build.file_hash == before:
                    state.reported_faults += faults
                    build.error = ""
                    result += ". The earlier version is kept"
        return result

    def _assemble(self, d: RoutingDecision) -> str:
        state = self.state
        moves = [f for f in state.open_faults if f.action == "move"]
        problem = "\n".join([state.problem, *(f"{f.object}: {f.problem}. {f.suggestion}" for f in moves)]).strip()
        if state.scene is not None:
            state.revision_rounds += 1
        layout = propose_layout(
            self.client, self.models.routing, self._full_prompt(), self.shop.measured_facts(), problem, d.reason
        )
        result = self.shop.assemble(layout)
        state.open_faults = [f for f in state.open_faults if f.action != "move"]
        return result

    def _criticise(self, d: RoutingDecision) -> str:
        state = self.state
        assert state.scene
        notes = "\n".join([c.change for c in self.shop.plan.conflicts] + self._measured())
        report = inspect(
            self.client,
            self.models.making,
            self._full_prompt(),
            self.shop.images(),
            self.shop.labels(),
            notes,
            d.reason,
        )
        state.critic_version = state.scene.version
        state.critic_rounds += 1
        return self._take(report)

    def _take(self, report: CriticReport) -> str:
        """Major faults must be corrected. Minor ones, and those beyond the limit, are reported."""
        state, names = self.state, set(self.shop.plan.names())
        last_round = state.critic_rounds > self.limits.critic_rounds
        for fault in report.faults:
            fault.object = self._which(fault.object, names)
            usable = fault.object in names or fault.action == "replan"
            if fault.action == "replan" and self._already_reported(fault.object):
                usable = False
            if fault.action == "rebuild" and fault.object in names:
                usable = state.builds[fault.object].critic_rounds < self.limits.critic_rounds
                usable = usable and fault.object not in state.locked
            if fault.action == "move" and (fault.object not in names or fault.object in state.locked):
                usable = False
            if fault.severity == "major" and usable and not last_round:
                state.open_faults.append(fault)
            else:
                state.reported_faults.append(fault)
        major = [f"{f.object}: {f.problem} ({f.action})" for f in state.open_faults]
        return "critic found: " + "; ".join(major) if major else f"critic found no major fault. {report.summary}"[:300]

    def _already_reported(self, said: str) -> bool:
        """ "Only 40 of 100 balls" is a decision that the report explains, not something to plan again."""
        plan = self.shop.plan
        groups = {o.group for o in plan.objects if said in (o.name, o.group)} | {said}
        return any(
            groups & set(c.objects) and max(c.original_numbers, default=0) > MOST_OBJECTS
            for c in plan.conflicts
            if c.problem.startswith(f"{max(c.original_numbers, default=0):g} x ")
        )

    def _which(self, said: str, names: set[str]) -> str:
        """The critic may say "mushrooms" for mushroom_1. Copies share one build, so the first one stands for all."""
        said = said.strip().lower().replace(" ", "_")
        if said in names:
            return said
        for o in self.shop.plan.objects:
            if said.rstrip("s") in (o.group.rstrip("s"), o.name.rstrip("s")):
                return o.name
        return said

    def _measured(self) -> list[str]:
        """What code already knows. An edited scene has no "before" image, so the critic also gets the changes."""
        notes = []
        if self.state.scene and not failed(self.state.scene.checks):
            notes.append("Measured by code: nothing floats, and objects that must not touch have a clear gap.")
        before = {p.object: p for p in self.state.old_placements}
        for p in self.state.placements:
            old = before.get(p.object)
            if old and abs(old.x - p.x) + abs(old.y - p.y) > 1:
                notes.append(
                    f"Measured by code: {p.object} was at x {old.x:.0f}, y {old.y:.0f} "
                    f"and is now at x {p.x:.0f}, y {p.y:.0f}."
                )
        for name, digest in self.state.old_files.items():
            build = self.state.builds.get(name)
            if build and build.status == "built" and build.file_hash != digest:
                old, new = self.shop.store.get(digest).extents, self.shop.store.get(build.file_hash).extents
                sizes = [" x ".join(f"{v:.1f}" for v in e) for e in (old, new)]
                notes.append(f"Measured by code: {name} was {sizes[0]} mm and is now {sizes[1]} mm (x, y, z).")
        return notes

    def _audit(self, d: RoutingDecision) -> str:
        audit = list_requirements(
            self.client, self.models.routing, self.state.request, self.state.edit_request, d.reason
        )
        self.state.audit_rounds += 1
        if self.state.plan is None:
            self.state.audit = audit
            return f"the prompt asks for {len(audit.items)} kinds of things"
        return self.shop.compare_with_prompt(audit)

    # Ending ---------------------------------------------------------------------------------------------------

    def end(self, reason: str) -> None:
        """Stops the run with the best scene so far and a list of what still fails."""
        state = self.state
        self.shop.salvage()
        state.finished, state.stop_reason = True, reason
        state.still_failing = still_failing(state)
        self.say(f"Stopped: {reason}")


def still_failing(state: RunState) -> list[str]:
    if state.best is None:
        return ["no scene could be built"]
    out = [r.line() for r in failed(state.best.checks)]
    out += [f"open visual fault: {f.object}: {f.problem}" for f in state.open_faults]
    out += [f"open audit problem: {p}" for p in state.audit_problems]
    if state.setup != "single" and state.audit_version != state.best.version:
        out.append("this scene was not compared with the prompt by the auditor")
    if state.setup == "full" and state.critic_version != state.best.version:
        out.append("this scene was not inspected by the visual critic")
    return out
