"""Answers from saved replies, so whole runs can be tested without the internet."""

from __future__ import annotations

import json
from collections import defaultdict, deque
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .client_interface import ModelError, ModelReply, ModelRequest


class RecordedClient:
    """Each agent has its own queue of replies, given back in order."""

    def __init__(self, replies: list[tuple[str, str]], trace: Callable[[dict[str, Any]], None] | None = None) -> None:
        self.queues: dict[str, deque[str]] = defaultdict(deque)
        for agent, text in replies:
            self.queues[agent].append(text)
        self.trace = trace or (lambda _: None)
        self.requests: list[ModelRequest] = []

    @classmethod
    def from_trace(cls, path: Path, trace: Callable[[dict[str, Any]], None] | None = None) -> RecordedClient:
        lines = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        return cls([(x["agent"], x["reply"]) for x in lines if x.get("reply")], trace)

    def ask(self, request: ModelRequest) -> ModelReply:
        self.requests.append(request)
        if not self.queues[request.agent]:
            raise ModelError(f"no recorded reply left for {request.agent}")
        text = self.queues[request.agent].popleft()
        self.trace({"agent": request.agent, "model": request.model, "reason": request.reason, "attempt": 1,
                    "result": "ok (recorded)", "tokens_in": 0, "tokens_out": 0, "cost_usd": 0.0, "seconds": 0.0,
                    "images": list(request.images), "reply": text})  # fmt: skip
        return ModelReply(text, request.model)
