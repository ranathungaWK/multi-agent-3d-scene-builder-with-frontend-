"""Extra check: everything the auditor read in the original prompt exists in the plan and the scene."""

from __future__ import annotations

import difflib
import re

from ..contracts.agent_messages import AuditList, RequiredItem
from ..contracts.scene_plan import BASE, ScenePlan

_SMALL = {"a", "an", "the", "of", "with", "on", "in", "and", "round", "solid", "closed", "hollow", "straight"}
_SAME = {
    "couch": "sofa",
    "bunny": "rabbit",
    "plate": "base",
    "sphere": "ball",
    "stairs": "staircase",
    "stair": "staircase",
    "stairway": "staircase",
    "bookcase": "bookshelf",
    "cup": "mug",
    "crenellation": "battlement",
    "merlon": "battlement",
    "archway": "arch",
    "tread": "step",
    "container": "box",
    "kitten": "cat",
}


def words(text: str) -> list[str]:
    found = []
    for word in re.findall(r"[a-z]+", text.lower()):
        if word.endswith("ves") and len(word) > 4:
            word = word[:-3] + "f"
        elif word.endswith(("ches", "shes", "xes", "sses")):
            word = word[:-2]
        elif word.endswith("s") and not word.endswith(("ss", "us")) and word not in _SAME:
            word = word[:-1]
        if word not in _SMALL:
            found.append(_SAME.get(word, word))
    return found


def _alike(a: list[str], b: list[str]) -> bool:
    if not a or not b:
        return False
    if a[-1] == b[-1] or set(a) <= set(b) or set(b) <= set(a):
        return True
    return difflib.SequenceMatcher(None, " ".join(a), " ".join(b)).ratio() > 0.8


def numbers_in(plan: ScenePlan) -> list[float]:
    values: list[float] = list(plan.edit_numbers)
    for o in plan.objects:
        values += o.size_mm.as_list()
        for f in o.features:
            values += f.numbers()
    if plan.base:
        values += [plan.base.width, plan.base.depth, plan.base.thickness]
    for c in plan.conflicts:
        values += c.original_numbers
    return values


def coverage_problems(audit: AuditList, plan: ScenePlan, in_scene: list[str], prompt: str) -> list[str]:
    """Plain sentences about what is missing or extra. Empty means everything is covered."""
    said = set(words(prompt))
    # The auditor can make mistakes too: only things that the prompt really says are used.
    audit = audit.model_copy(update={"items": [i for i in audit.items if set(words(i.item)) & said]})
    audit = _added_up(audit)
    problems = _extra(audit, plan, said)
    texts = " ".join(f"{o.name} {o.description}" for o in plan.objects)
    kinds = " ".join(f.kind + (" handrail" if f.handrail_side else "") for o in plan.objects for f in o.features)
    all_words = set(words(f"{texts} {kinds}".replace("_", " ")))
    for item in audit.items:
        wanted = words(item.item)
        same = [
            o for o in plan.objects
            if _alike(wanted, words(o.group.replace("_", " "))) or _alike(wanted, words(re.sub(r"[_\d]+", " ", o.name)))
        ]  # fmt: skip
        if not same and wanted[-1] == BASE:
            if plan.base is None:
                problems.append("the prompt asks for a base, but the plan has none")
            continue
        if same and not item.is_part_of_another_item:
            built = [o for o in same if o.name in in_scene]
            limited = any(item.count in c.original_numbers and same[0].group in c.objects for c in plan.conflicts)
            if limited:  # The plan says openly that fewer are built.
                continue
            if len(same) != item.count:
                problems.append(f"the prompt asks for {item.count} x {item.item}, but the plan has {len(same)}")
            elif len(built) != item.count:
                problems.append(f"the prompt asks for {item.count} x {item.item}, but the scene has {len(built)}")
            continue
        if same:
            continue
        if not set(wanted) & all_words:
            problems.append(f"the prompt asks for {item.count} x {item.item}, but the plan never mentions it")
            continue
        for o in plan.objects:  # Holes in several directions are separate features, so they are added up.
            counts = [f.count for f in o.features if f.kind.rstrip("s") == wanted[-1].rstrip("s")]
            if counts and sum(counts) != item.count:
                problems.append(f"the prompt asks for {item.count} x {item.item}, but {o.name} has {sum(counts)}")
    known = numbers_in(plan)
    for value in [v for v in audit.sizes_mm if v > 0]:
        if not any(abs(value - k) < 0.01 for k in known) and value not in unmeasured_sizes(audit, plan, prompt):
            problems.append(f"the prompt states {value:g} mm, but no size in the plan uses it")
    return problems


def _added_up(audit: AuditList) -> AuditList:
    """The auditor may write "cube" three times instead of "3 cubes"."""
    merged: dict[tuple[str, bool], RequiredItem] = {}
    for item in audit.items:
        key = (" ".join(words(item.item)), item.is_part_of_another_item)
        same = merged.get(key)
        merged[key] = same.model_copy(update={"count": same.count + item.count}) if same else item
    return audit.model_copy(update={"items": list(merged.values())})


def unmeasured_sizes(audit: AuditList, plan: ScenePlan, prompt: str) -> list[float]:
    """Sizes of details such as a cut-out. The plan has no field for them, but the modeller reads them in the
    description. They count as covered, and the report says that they were not measured. The size of an object itself
    ("a 20 mm cube") never counts: that one has to be in the plan, where it is measured."""
    known = numbers_in(plan)
    told = [float(n) for o in plan.objects for n in re.findall(r"\d+(?:\.\d+)?(?= ?mm)", o.description)]
    names = "|".join({re.sub(r"[_0-9]+", " ", o.group).strip().replace(" ", ".?") for o in plan.objects})
    own = [float(n) for n in re.findall(rf"(\d+(?:\.\d+)?) ?mm (?:\w+ )?(?:{names})", prompt.lower())]
    return [v for v in audit.sizes_mm if v in told and v not in own and not any(abs(v - k) < 0.01 for k in known)]


def _extra(audit: AuditList, plan: ScenePlan, said: set[str]) -> list[str]:
    """Objects that neither the prompt nor the auditor names were invented by the planner."""
    known = [words(i.item) for i in audit.items]
    out = []
    for o in plan.objects:
        name = words(o.group.replace("_", " "))
        if name and not set(name) & said and not any(_alike(k, name) for k in known):
            out.append(f"the prompt never asks for {o.name}: remove it")
    return out
