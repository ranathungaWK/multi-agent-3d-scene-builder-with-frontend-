"""Limits, model names and tolerances. Change behaviour here, not inside the modules."""

from __future__ import annotations

import os
import re
from pathlib import Path

from pydantic import BaseModel


class RunLimits(BaseModel):
    """A run always ends when one of these is reached."""

    steps: int = 40
    tokens: int = 300_000
    cost_usd: float = 0.06
    tries_per_object: int = 3
    critic_rounds: int = 2
    audit_rounds: int = 2


class Models(BaseModel):
    """Open-weight Qwen models only. model_client/allowed_models.py enforces this."""

    routing: str = "qwen/qwen4-35b-a3b"
    making: str = "qwen/qwen3.8-27b"
    backup: str = "qwen/qwen3.6-35b-a3b"


class Settings(BaseModel):
    limits: RunLimits = RunLimits()
    models: Models = Models()
    runs_dir: Path = Path("runs")
    sandbox_seconds: int = 60


def load_env_file(path: Path = Path(".env")) -> None:
    """Reads KEY=value lines into the environment without overwriting existing values."""
    if not path.is_file():
        return
    raw = path.read_bytes()
    try:  # Windows editors may save UTF-16, or put an invisible mark at the start.
        text = raw.decode("utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig")
    except UnicodeDecodeError as error:
        raise ValueError(f"the file {path} cannot be read: save it as plain text (UTF-8)") from error
    for line in text.splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            key, value = line.split("=", 1)
            value = re.sub(r"\s+#.*$", "", value).strip().strip("\"'")
            os.environ.setdefault(key.strip().removeprefix("export ").strip(), value)
