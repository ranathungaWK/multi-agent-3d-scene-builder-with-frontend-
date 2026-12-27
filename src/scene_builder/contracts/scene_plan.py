"""The scene plan: which objects exist, their sizes, relations and any conflicts."""

from __future__ import annotations

import hashlib
import json
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Name = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,39}$")]
Axis = Literal["x", "y", "z"]
RelationKind = Literal["beside", "in_front_of", "behind", "left_of", "right_of", "opposite_side_of", "not_touching"]
BASE = "base"
MOST_OBJECTS = 40


class Strict(BaseModel):
    """Rejects unknown fields, so a malformed AI reply cannot slip through."""

    model_config = ConfigDict(extra="forbid")


class Size(Strict):
    """Outer size in millimetres."""

    x: float = Field(gt=0, le=2000)
    y: float = Field(gt=0, le=2000)
    z: float = Field(gt=0, le=2000)

    def as_list(self) -> list[float]:
        return [self.x, self.y, self.z]


class Feature(Strict):
    """A measurable part of one object, such as a hole or a set of steps."""

    kind: Literal["hole", "opening", "steps", "shelves"]
    count: int = Field(default=1, ge=1, le=100)
    axis: Axis = "z"
    diameter: float | None = None
    width: float | None = None
    depth: float | None = None
    height: float | None = None
    handrail_side: Literal["left", "right"] | None = None

    def numbers(self) -> list[float]:
        return [v for v in (self.diameter, self.width, self.depth, self.height) if v is not None]


class SceneObject(Strict):
    """One object, built and saved separately."""

    name: Name
    group: Name
    method: Literal["cad", "organic"]
    description: str = Field(max_length=1500)
    size_mm: Size
    stated_axes: list[Axis] = Field(default_factory=list)
    features: list[Feature] = Field(default_factory=list)
    support: Name | None = None
    inside: Name | None = None
    cavity_mm: Size | None = None
    copies: int = Field(default=1, ge=1, le=100_000)  # The planner may write "100 balls" once. Code expands it.

    def build_key(self) -> str:
        """Hash of everything that affects the shape. Same key means the same shape can be reused."""
        data = self.model_dump(include={"group", "method", "description", "size_mm", "features", "cavity_mm"})
        return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()[:24]


class Relation(Strict):
    """Where one object is compared with another."""

    subject: Name
    kind: RelationKind
    target: Name


class Base(Strict):
    """A flat plate under the scene."""

    width: float = Field(gt=0, le=2000)
    depth: float = Field(gt=0, le=2000)
    thickness: float = Field(default=3.0, ge=1.2, le=50)
    stated: bool = False


class Conflict(Strict):
    """Something the prompt asks for that cannot be built as written."""

    problem: str
    change: str
    rejected_option: str = ""
    original_numbers: list[float] = Field(default_factory=list)
    objects: list[str] = Field(default_factory=list)


class ScenePlan(Strict):
    """The whole scene."""

    base: Base | None = None
    objects: list[SceneObject] = Field(min_length=1, max_length=MOST_OBJECTS)
    relations: list[Relation] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    conflicts: list[Conflict] = Field(default_factory=list)
    edit_numbers: list[float] = Field(default_factory=list)

    @model_validator(mode="after")
    def names_must_match(self) -> ScenePlan:
        names = [o.name for o in self.objects]
        if len(set(names)) != len(names):
            raise ValueError("object names must be unique")
        if BASE in names:
            raise ValueError("'base' is reserved: describe the base in the base field")
        known = {*names, BASE}
        for o in self.objects:
            for other in (o.support, o.inside):
                if other is not None and (other not in known or other == o.name):
                    raise ValueError(f"{o.name} refers to unknown object '{other}'")
        for r in self.relations:
            if r.subject not in known or r.target not in known:
                raise ValueError(f"relation refers to unknown object: {r.subject} {r.kind} {r.target}")
        for o in self.objects:
            seen, parent = {o.name}, o.support or o.inside
            while parent and parent != BASE:
                if parent in seen:
                    raise ValueError(f"{o.name} is part of a support loop")
                seen.add(parent)
                p = self.get(parent)
                parent = p.support or p.inside
        return self

    def get(self, name: str) -> SceneObject:
        for o in self.objects:
            if o.name == name:
                return o
        raise KeyError(name)

    def names(self) -> list[str]:
        return [o.name for o in self.objects]

    def parent(self, name: str) -> str | None:
        o = self.get(name)
        return o.inside or o.support or (BASE if self.base else None)


class Placement(Strict):
    """Final position of one object. x and y are its centre, z is its lowest point."""

    object: Name
    x: float
    y: float
    z: float = 0.0
    rotation_deg: float = 0.0
