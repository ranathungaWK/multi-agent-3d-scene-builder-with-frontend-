"""The CAD modeller: writes build123d code for one exact, hard-edged object."""

from __future__ import annotations

import re

from ..contracts.scene_plan import SceneObject
from ..model_client.client_interface import ModelClient, ModelRequest
from .common import instructions

LOOK = """

The images show what your previous code REALLY produced. The complaint is about these images, so do not trust the
comments in the code. First compare the images with the description: a part may be missing, hidden inside another part
or turned the wrong way. Then write code that visibly looks different in the place that was criticised."""


def describe(item: SceneObject) -> str:
    """The part of the plan one modeller needs, in plain words."""
    s = item.size_mm
    lines = [
        f"Object: {item.name.replace('_', ' ')}",
        f"Description: {item.description}",
        f"Outer size: x = {s.x:g}, y = {s.y:g}, z = {s.z:g} mm",
    ]
    if item.stated_axes:
        lines.append(f"Exact sizes (within 0.5 mm): {', '.join(item.stated_axes)}")
    if item.cavity_mm:
        c = item.cavity_mm
        lines.append(
            f"It is a closed hollow box. The empty space inside is exactly {c.x:g} x {c.y:g} x {c.z:g} mm, centred, "
            "with walls on all six sides and no opening."
        )
    for f in item.features:
        size = ", ".join(f"{k} {v:g} mm" for k, v in f.model_dump().items() if isinstance(v, float))
        side = f", handrail on the {f.handrail_side}" if f.handrail_side else ""
        lines.append(f"Must have: {f.count} x {f.kind} along the {f.axis} axis{': ' + size if size else ''}{side}")
        if f.handrail_side and f.width:
            lines.append(
                f"Every step is a full {f.width:g} mm wide, measured WITHOUT the handrail. The handrail is extra and "
                f"makes the whole object {s.x:g} mm wide. It ends about 15 mm above the top step. "
                f"Copy the stairs pattern from your rules exactly, with n, w, h, d, rail = {f.count}, {f.width:g}, "
                f"{f.height or 5:g}, {f.depth or 8:g}, 15. This is more important than the description."
            )
    return "\n".join(lines)


def only_this(item: SceneObject, others: list[str] | None) -> str:
    """Descriptions sometimes mention a neighbour. Without this line, a ball "on a cube" came out with its own cube."""
    if not others:
        return ""
    names = ", ".join(sorted({re.sub(r"_\d+$", "", o).replace("_", " ") for o in others}))
    return f"\nBuild ONLY the {re.sub(r'[_0-9]+$', '', item.name).replace('_', ' ')}. Others build these: {names}."


def write_code(
    client: ModelClient,
    model: str,
    item: SceneObject,
    last_code: str,
    problem: str,
    reason: str,
    tries: int = 0,
    images: dict[str, bytes] | None = None,
    others: list[str] | None = None,
) -> str:
    text = describe(item) + only_this(item, others)
    if last_code:
        text += f"\n\nPrevious code:\n```python\n{last_code}\n```"
    if problem:
        text += f"\n\nProblem with the previous version:\n{problem}\nFix exactly this and keep everything else."
    if images:
        text += LOOK
    reply = client.ask(
        ModelRequest(
            agent="cad_modeller",
            model=model,
            system=instructions("cad_modeller"),
            text=text,
            reason=reason,
            images=images or {},
            max_output=3500,
            temperature=min(0.9, 0.3 + 0.15 * tries),  # Later tries dare more, so they do not repeat a mistake.
        )
    )
    return extract_code(reply.text)


def extract_code(text: str) -> str:
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return (blocks[-1] if blocks else text).strip()[:20_000]
