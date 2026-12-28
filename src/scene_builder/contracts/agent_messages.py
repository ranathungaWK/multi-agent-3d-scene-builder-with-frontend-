"""What each AI agent must return. Code validates every reply against these shapes."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import Field

from .scene_plan import Name, Relation, SceneObject, Size, Strict

AgentName = Literal[
    "planner", "cad_modeller", "organic_modeller", "assembler", "visual_critic", "prompt_auditor", "finish"
]


class RequestReading(Strict):
    """Request reader: whether there is something to build, and the request in correct English."""

    kind: Literal["scene", "question", "unclear"]
    message: str = ""
    english: str = ""


class RoutingDecision(Strict):
    """Supervisor: who works next and why."""

    reason: str
    next_agent: AgentName
    target: str | None = None


class ObjectChange(Strict):
    """Planner, when editing: a new size or description for one existing object."""

    object: Name
    new_size_mm: Size | None = None
    changed_axes: list[Literal["x", "y", "z"]] = Field(default_factory=list)
    new_description: str | None = None
    drop_opening: bool = False  # The plan wrongly said that this object can be seen through.


class ObjectMove(Strict):
    """Planner, when editing: a new position for one existing object."""

    object: Name
    kind: Literal["opposite_side_of", "beside", "in_front_of", "behind", "left_of", "right_of"]
    target: Name


class PlanEdit(Strict):
    """Planner, when editing: only what changes. Everything else stays untouched."""

    changes: list[ObjectChange] = Field(default_factory=list)
    moves: list[ObjectMove] = Field(default_factory=list)
    add: list[SceneObject] = Field(default_factory=list)
    remove: list[Name] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)


Vec = Annotated[list[float], Field(min_length=3, max_length=3)]


class Blob(Strict):
    """Organic modeller: one simple rounded shape. Code makes the copies, so they are exact.

    Models must write the fields in this order, so the worked examples in the instructions use the same order.
    """

    part: str
    shape: Literal["ellipsoid", "capsule"]
    operation: Literal["add", "cut"] = "add"
    center: Vec | None = None
    radii: Vec | None = None
    rotation_deg: Vec | None = None
    start: Vec | None = None
    via: Vec | None = None  # A capsule bends through this point
    end: Vec | None = None
    start_radius: float | None = None
    end_radius: float | None = None  # 0 makes a pointed tip
    ring: int | None = Field(default=None, ge=0, le=24)  # Copies spread evenly around the line x = 0, y = 0
    mirror: bool | None = None  # Also on the other side of x = 0
    blend_mm: float | None = Field(default=None, ge=0, le=20)  # Only for this part


class OrganicShape(Strict):
    """Organic modeller: shapes blended together into one body."""

    blend_mm: float = Field(ge=0, le=20)
    blobs: list[Blob] = Field(min_length=1, max_length=60)


class PositionHint(Strict):
    object: Name
    x: float
    y: float
    rotation_deg: float = 0.0


class Layout(Strict):
    """Assembler: roughly where each object goes. Code works out the exact position."""

    reason: str
    positions: list[PositionHint]
    extra_relations: list[Relation] = Field(default_factory=list)


class SeenCount(Strict):
    item: str
    expected_from_prompt: int
    seen: int
    looks_like: str = ""


class Fault(Strict):
    """Visual critic: one visible mistake."""

    object: str
    problem: str
    suggestion: str
    action: Literal["rebuild", "move", "replan"]
    severity: Literal["major", "minor"]


class CriticReport(Strict):
    counts: list[SeenCount] = Field(default_factory=list)
    faults: list[Fault] = Field(default_factory=list)
    summary: str = ""


class RequiredItem(Strict):
    """Prompt auditor: one thing the prompt asks for."""

    item: str
    count: int = Field(ge=1)
    is_part_of_another_item: bool = False


class AuditList(Strict):
    items: list[RequiredItem]
    sizes_mm: list[float] = Field(default_factory=list)


def strict_schema(model: type[Strict]) -> dict[str, Any]:
    """JSON schema in the strict form providers accept: every field required, no extras.

    Only the many small shapes may leave fields out. Models filled unused fields with nonsense, and it cost tokens.
    """

    def clean(node: Any) -> Any:
        if isinstance(node, list):
            return [clean(n) for n in node]
        if not isinstance(node, dict):
            return node
        drop = {
            "default",
            "title",
            "pattern",
            "minimum",
            "maximum",
            "exclusiveMinimum",
            "maxLength",
            "minLength",
            "minItems",
            "maxItems",
        }
        out: dict[str, Any] = {}
        for key, value in node.items():
            if key == "properties":
                out[key] = {name: clean(v) for name, v in value.items()}
            elif key not in drop:
                out[key] = clean(value)
        if "properties" in out:
            out["required"] = ["part", "shape"] if node.get("title") == "Blob" else list(out["properties"])
            out["additionalProperties"] = False
        return out

    return clean(model.model_json_schema())
