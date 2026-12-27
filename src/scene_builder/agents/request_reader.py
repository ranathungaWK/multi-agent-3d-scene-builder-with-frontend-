"""Reads the request before any work starts: is it a scene, a question, or not understandable?

It also translates the request or corrects its spelling, because later checks compare English words.
"""

from __future__ import annotations

import re

from ..contracts.agent_messages import RequestReading
from ..model_client.client_interface import ModelClient
from .common import BadReply, ask_for, wrap_prompt

NUMBER = re.compile(r"\d+(?:[.,]\d+)?")
FALLBACK = "Please describe an object or a scene to build, for example: a round table with a mug on it."


def read_request(client: ModelClient, model: str, prompt: str, scene_so_far: str = "") -> RequestReading:
    """A request that cannot be judged counts as a scene, so a real one is never refused by accident."""
    text = wrap_prompt(prompt).replace("The user request describes a scene. It", "The user request")
    if scene_so_far:
        text += f"\n\nThis asks for a CHANGE to an existing scene. The existing scene:\n{wrap_prompt(scene_so_far)}"
    try:
        found = ask_for(client, RequestReading, "request_reader", model, text, "read the request", max_output=1500)
    except BadReply:
        return RequestReading(kind="scene")
    if found.kind != "scene":
        found.message = found.message.strip()[:600] or FALLBACK
    if found.english.strip() == prompt.strip() or not same_numbers(prompt, found.english):
        found.english = ""
    return found


def same_numbers(original: str, english: str) -> bool:
    """A translation may not lose, add or change a number written in digits."""
    return sorted(_numbers(original)) == sorted(_numbers(english))


def _numbers(text: str) -> list[float]:
    return [float(n.replace(",", ".")) for n in NUMBER.findall(text)]
