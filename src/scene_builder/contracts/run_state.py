"""Progress of one run. It is saved after every step, so a killed run can continue."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from .agent_messages import AuditList, Fault, PositionHint
from .check_results import CheckResult
from .scene_plan import Placement, ScenePlan


class ObjectBuild(BaseModel):
    """What happened when one object was built."""

    status: Literal["waiting", "built", "failed"] = "waiting"
    build_key: str = ""
    file_hash: str = ""
    source: str = ""
    error: str = ""
    attempts: int = 0
    critic_rounds: int = 0
    checks: list[CheckResult] = Field(default_factory=list)


class SceneResult(BaseModel):
    """One assembled scene and its measurements."""

    version: int
    checks: list[CheckResult]
    placements: list[Placement]
    file_hash: str
    images: list[str] = Field(default_factory=list)


class StepRecord(BaseModel):
    step: int
    agent: str
    target: str | None
    reason: str
    outcome: str = ""


class RunState(BaseModel):
    prompt: str
    request_read: bool = False
    english_prompt: str = ""  # Only if the prompt was in another language or had spelling mistakes.
    english_edit: str = ""
    answer: str = ""  # What the user is told when the text was no scene. Nothing is built then.
    setup: Literal["full", "no_vision", "single"] = "full"
    edit_text: str | None = None
    edit_of: str | None = None
    fault: str | None = None
    fault_done: bool = False
    locked: list[str] = Field(default_factory=list)

    old_plan: ScenePlan | None = None
    old_placements: list[Placement] = Field(default_factory=list)
    old_sources: dict[str, str] = Field(default_factory=dict)
    old_files: dict[str, str] = Field(default_factory=dict)

    plan: ScenePlan | None = None
    planner_feedback: str = ""
    planner_calls: int = 0
    builds: dict[str, ObjectBuild] = Field(default_factory=dict)
    placements: list[Placement] = Field(default_factory=list)
    hints: list[PositionHint] = Field(default_factory=list)

    scene: SceneResult | None = None
    scene_version: int = 0
    best: SceneResult | None = None
    problem: str = ""
    placement_failures: int = 0

    critic_version: int = -1
    critic_rounds: int = 0
    open_faults: list[Fault] = Field(default_factory=list)
    reported_faults: list[Fault] = Field(default_factory=list)

    audit: AuditList | None = None
    audit_version: int = -1
    audit_rounds: int = 0
    audit_problems: list[str] = Field(default_factory=list)

    steps: list[StepRecord] = Field(default_factory=list)
    revision_rounds: int = 0
    tokens: int = 0
    cost_usd: float = 0.0
    seconds: float = 0.0
    finished: bool = False
    stop_reason: str = ""
    still_failing: list[str] = Field(default_factory=list)

    @property
    def request(self) -> str:
        """What the agents read: the prompt in correct English."""
        return self.english_prompt or self.prompt

    @property
    def edit_request(self) -> str | None:
        return self.english_edit or self.edit_text
