"""The supervisor: reads the state of the run and chooses which agent works next, with a reason."""

from __future__ import annotations

import json
from typing import Any, Literal

from pydantic import create_model

from ..contracts.agent_messages import RoutingDecision
from ..model_client.client_interface import ModelClient
from .common import ask_for, wrap_prompt


def choose_next(client: ModelClient, model: str, prompt: str, summary: dict[str, Any], refusal: str) -> RoutingDecision:
    text = f"{wrap_prompt(prompt)}\n\nState of the run:\n{json.dumps(summary, indent=1)}"
    if refusal:
        text += f"\n\nYour last choice was refused: {refusal}\nChoose something else."
    form = _only_possible(summary["possible_now"]) if refusal else RoutingDecision
    return ask_for(client, form, "supervisor", model, text, "choose the next agent", max_output=400)


def _only_possible(options: list[dict[str, Any]]) -> type[RoutingDecision]:
    """After a refused choice, the answer form offers only what can work now. The supervisor still picks which."""
    agents = Literal[tuple(dict.fromkeys(o["next_agent"] for o in options))]  # type: ignore[valid-type]
    return create_model("RoutingDecision", __base__=RoutingDecision, next_agent=(agents, ...))  # type: ignore[arg-type, call-overload, no-any-return]
