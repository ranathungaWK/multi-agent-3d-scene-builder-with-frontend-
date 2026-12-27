"""Extra check: a ball, cube or pyramid in the plan really has that shape, not only that size."""

from __future__ import annotations

import math
import re

import trimesh

from ..contracts.check_results import CheckResult
from ..contracts.scene_plan import SceneObject

# How much of its bounding box the outer shape fills.
ROUND = math.pi / 6
FILLS = {"ball": (ROUND - 0.06, ROUND + 0.06), "sphere": (ROUND - 0.06, ROUND + 0.06), "cube": (0.94, 1.0)}
FILLS["pyramid"] = (0.3, 0.6)  # A smooth one fills 1/3, one with large steps more. A cone fills only 0.26.


def check_basic_shape(mesh: trimesh.Trimesh, item: SceneObject) -> list[CheckResult]:
    """Holes and hollows do not matter, because the outer hull is measured. Other objects are not judged."""
    kind = re.sub(r"[_0-9]+$", "", item.name)
    if kind not in FILLS:
        return []
    share, (low, high) = float(mesh.convex_hull.volume / mesh.extents.prod()), FILLS[kind]
    return [
        CheckResult(
            check="shape",
            applied_to=item.name,
            passed=low <= share <= high + 1e-6,
            measured=f"fills {share:.0%} of its bounding box",
            limit=f"a {kind} fills {low:.0%} to {high:.0%}",
            advice=f"Build one plain {kind} that fills the whole outer size, and nothing else."
            + (" Its base has four corners, it is not a cone." if kind == "pyramid" else ""),
        )
    ]
