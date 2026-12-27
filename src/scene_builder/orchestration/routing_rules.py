"""Says which choices are possible right now. It never says which one is right: the supervisor decides."""

from __future__ import annotations

import re
from typing import Any

from ..contracts.agent_messages import RoutingDecision
from ..contracts.check_results import failed
from ..contracts.run_state import RunState
from ..settings import RunLimits

NEEDS_REBUILD = {"rebuild"}


def scene_is_good(state: RunState) -> bool:
    return state.scene is not None and not failed(state.scene.checks)


def critic_wanted(state: RunState, limits: RunLimits) -> bool:
    if state.setup != "full" or state.scene is None:
        return False
    return state.critic_version != state.scene.version and state.critic_rounds <= limits.critic_rounds


def tries_left(state: RunState, name: str, limits: RunLimits) -> bool:
    return state.builds[name].attempts < 2 * limits.tries_per_object


def _faults(state: RunState, action: str) -> list[str]:
    return [f.object for f in state.open_faults if f.action == action]


def possible(state: RunState, limits: RunLimits) -> list[dict[str, Any]]:
    """Every choice that can work now, with the facts behind it."""
    if state.plan is None:
        out = [{"next_agent": "planner", "target": None, "why_possible": "no plan exists yet"}]
        if state.audit is None:
            out.append({"next_agent": "prompt_auditor", "target": None, "why_possible": "can read the prompt first"})
        return out
    out = []
    edit_waiting = state.edit_text is not None and state.planner_calls == 0
    if edit_waiting:
        return [{"next_agent": "planner", "target": None, "why_possible": "the requested edit is not in the plan yet"}]
    builds, kinds = state.builds, {o.name: o.method for o in state.plan.objects}
    for name, build in builds.items():
        agent = "cad_modeller" if kinds[name] == "cad" else "organic_modeller"
        if not tries_left(state, name, limits):
            continue
        if build.status == "waiting":
            out.append({"next_agent": agent, "target": name, "why_possible": "not built yet"})
        elif build.status == "failed":
            out.append({"next_agent": agent, "target": name, "why_possible": f"failed: {build.error[:160]}"})
        elif name in _faults(state, "rebuild"):
            fault = next(f for f in state.open_faults if f.object == name and f.action == "rebuild")
            out.append({"next_agent": agent, "target": name, "why_possible": f"critic: {fault.problem[:160]}"})

    ready = all(b.status == "built" for b in builds.values())
    if ready and state.placement_failures < 6:
        if state.scene is None:
            why = "all objects are built" + (f", last attempt: {state.problem[:160]}" if state.problem else "")
            out.append({"next_agent": "assembler", "target": None, "why_possible": why})
        elif not scene_is_good(state) or _faults(state, "move"):
            why = state.problem[:200] or "the critic asks for a move"
            if state.revision_rounds < 12:
                out.append({"next_agent": "assembler", "target": None, "why_possible": why})

    if state.planner_calls < 6:
        lost = [n for n, b in builds.items() if b.status == "failed" and b.attempts >= limits.tries_per_object]
        if state.audit_problems and state.audit_rounds <= limits.audit_rounds:
            why = "audit: " + "; ".join(state.audit_problems)
            out.append({"next_agent": "planner", "target": None, "why_possible": why[:300]})
        elif state.placement_failures and state.scene is None and state.problem:
            out.append(
                {"next_agent": "planner", "target": None, "why_possible": f"does not fit: {state.problem[:200]}"}
            )
        elif lost:
            why = f"{', '.join(lost)} keeps failing and may need a simpler description"
            out.append({"next_agent": "planner", "target": None, "why_possible": why})
        elif _faults(state, "replan"):
            out.append(
                {"next_agent": "planner", "target": None, "why_possible": "critic: something is missing or extra"}
            )

    if critic_wanted(state, limits):
        out.append({"next_agent": "visual_critic", "target": None, "why_possible": "this scene has not been looked at"})
    if audit_wanted(state, limits):
        out.append({"next_agent": "prompt_auditor", "target": None, "why_possible": "this version is not audited"})
    if may_finish(state, limits):
        out.append({"next_agent": "finish", "target": None, "why_possible": "all checks and inspections are done"})
    return out


def audit_wanted(state: RunState, limits: RunLimits) -> bool:
    version = state.scene.version if state.scene else 0
    if state.scene is None and state.scene_version > 0:
        return False
    return state.audit_version != version and state.audit_rounds <= limits.audit_rounds + 2


def may_finish(state: RunState, limits: RunLimits) -> bool:
    if not scene_is_good(state) or state.open_faults or state.audit_problems:
        return False
    assert state.scene
    audited = state.audit_version == state.scene.version
    return audited and not critic_wanted(state, limits)


def refusal(state: RunState, decision: RoutingDecision, limits: RunLimits) -> str:
    """Empty if the choice can work. Otherwise the reason, which goes back to the supervisor."""
    options = possible(state, limits)
    for option in options:
        if option["next_agent"] == decision.next_agent:
            if option["target"] is None or option["target"] == decision.target:
                return ""
    if decision.next_agent == "finish":
        missing = []
        if not scene_is_good(state):
            missing.append("the scene is missing or has failed checks")
        if state.open_faults or critic_wanted(state, limits):
            missing.append("the visual inspection is not done")
        if state.audit_problems or audit_wanted(state, limits):
            missing.append("the prompt audit is not done or found problems")
        return "cannot finish: " + "; ".join(missing or ["other work is still open"])
    choices = ", ".join(f"{o['next_agent']}({o['target'] or ''})" for o in options)
    return f"{decision.next_agent}({decision.target or ''}) cannot work now. Possible: {choices}"


def _seen(outcome: str) -> str:
    """The supervisor is never told that a fault was injected: the checks have to find it."""
    return re.sub(r" ?\(injected fault: [^)]*\)", "", outcome)[:140]


def summary(state: RunState, limits: RunLimits) -> dict[str, Any]:
    """What the supervisor sees."""
    names = set(state.plan.names()) if state.plan else set()
    recent = [s for s in state.steps[-5:] if s.target is None or s.target in names]
    return {
        "objects": {n: f"{b.status}, {b.attempts} tries" for n, b in state.builds.items()},
        "scene": "none"
        if state.scene is None
        else {
            "version": state.scene.version,
            "failed_checks": [r.line() for r in failed(state.scene.checks)][:8],
            "inspected_by_critic": state.critic_version == state.scene.version,
            "audited": state.audit_version == state.scene.version,
        },
        "critic_faults": [f"{f.object}: {f.problem} ({f.action})" for f in state.open_faults],
        "audit_problems": state.audit_problems,
        "conflicts_already_resolved": [c.change for c in state.plan.conflicts] if state.plan else [],
        "recent_steps": [f"{s.agent}({s.target or ''}): {_seen(s.outcome)}" for s in recent],
        "budget_left": f"{limits.steps - len(state.steps)} steps, ${limits.cost_usd - state.cost_usd:.3f}",
        "possible_now": possible(state, limits),
    }
