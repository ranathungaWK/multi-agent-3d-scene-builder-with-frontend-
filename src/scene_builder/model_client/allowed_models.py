"""The only models this program may use: open-weight Qwen models on OpenRouter.

Qwen's `plus`, `max` and `flash` models have no published weights, so they are not listed and are refused.
"""

from __future__ import annotations

from pydantic import BaseModel


class ModelInfo(BaseModel):
    weights: str
    licence: str
    max_input_usd: float  # Highest price we accept, per million tokens
    max_output_usd: float


ALLOWED = {
    "qwen/qwen4-35b-a3b": ModelInfo(
        weights="https://huggingface.co/Qwen/Qwen4-35B-A3B", licence="Apache-2.0",
        max_input_usd=0.06, max_output_usd=0.36,
    ),
    "qwen/qwen3.8-27b": ModelInfo(
        weights="https://huggingface.co/Qwen/Qwen3.8-27B", licence="Apache-2.0",
        max_input_usd=0.25, max_output_usd=2.0,
    ),
    "qwen/qwen3.6-35b-a3b": ModelInfo(
        weights="https://huggingface.co/Qwen/Qwen3.6-35B-A3B", licence="Apache-2.0",
        max_input_usd=0.12, max_output_usd=0.95,
    ),
}  # fmt: skip


class ModelNotAllowed(ValueError):
    pass


def require_allowed(model: str) -> ModelInfo:
    if model not in ALLOWED:
        raise ModelNotAllowed(f"'{model}' is not on the list of open-weight Qwen models")
    return ALLOWED[model]


def same_model(asked: str, answered: str) -> bool:
    """OpenRouter may answer with a dated name such as qwen/qwen3.8-27b-20260901."""
    return answered == asked or answered.startswith((asked + "-2", asked + ":"))
