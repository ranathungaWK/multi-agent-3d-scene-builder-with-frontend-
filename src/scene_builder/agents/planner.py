"""The planner: turns the prompt into a scene plan, or an edit into the smallest possible change."""

from __future__ import annotations

import json

from ..contracts.agent_messages import PlanEdit
from ..contracts.scene_plan import ScenePlan
from ..model_client.client_interface import ModelClient
from .common import ask_for, wrap_prompt


def make_plan(client: ModelClient, model: str, prompt: str, reason: str) -> ScenePlan:
    return ask_for(client, ScenePlan, "planner", model, wrap_prompt(prompt), reason, max_output=5000)


def change_plan(
    client: ModelClient,
    model: str,
    prompt: str,
    plan: ScenePlan,
    edit: str | None,
    problems: str,
    reason: str,
    repair: bool = False,
) -> PlanEdit:
    current = plan.model_dump(exclude={"conflicts", "assumptions", "edit_numbers"}, exclude_none=True)
    text = f"{wrap_prompt(prompt)}\n\nCurrent plan:\n{json.dumps(current)}"
    if edit and repair:
        text += f"\n\nThe user also asked for this edit. The plan must fulfil it, so keep it:\n{wrap_prompt(edit)}"
    elif edit:
        text += f"\n\nThe user now asks for this edit:\n{wrap_prompt(edit)}"
    if problems:
        text += f"\n\nProblems to solve:\n{problems}"
    return ask_for(client, PlanEdit, "planner_edit", model, text, reason, max_output=3000)
