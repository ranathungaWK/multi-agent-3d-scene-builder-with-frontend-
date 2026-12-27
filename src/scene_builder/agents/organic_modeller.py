"""The organic modeller: describes an animal or natural shape as blended ellipsoids and capsules."""

from __future__ import annotations

from ..contracts.agent_messages import OrganicShape
from ..contracts.scene_plan import SceneObject
from ..model_client.client_interface import ModelClient
from .cad_modeller import LOOK, describe, only_this
from .common import ask_for


def describe_shape(
    client: ModelClient,
    model: str,
    item: SceneObject,
    last: str,
    problem: str,
    reason: str,
    tries: int = 0,
    images: dict[str, bytes] | None = None,
    others: list[str] | None = None,
) -> OrganicShape:
    text = describe(item) + only_this(item, others)
    if last:
        text += f"\n\nPrevious shape:\n{last}"
    if problem:
        text += f"\n\nProblem with the previous version:\n{problem}\nFix exactly this and keep everything else."
    if images:
        text += LOOK.replace("code", "shapes")
    return ask_for(
        client, OrganicShape, "organic_modeller", model, text, reason, images=images, tries=tries, max_output=4500
    )
