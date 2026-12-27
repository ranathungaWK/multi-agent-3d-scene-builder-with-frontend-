"""Sends requests to OpenRouter, retries failures and records every attempt."""

from __future__ import annotations

import base64
import os
import random
import re
import time
from collections.abc import Callable
from typing import Any

import httpx

from .allowed_models import require_allowed, same_model
from .client_interface import FatalModelError, ModelError, ModelReply, ModelRequest
from .secret_filter import clean
from .spending import Spending, worst_case_usd

URL = "https://openrouter.ai/api/v1/chat/completions"
RETRY = {408, 409, 425, 429, 500, 502, 503, 504, 520, 522, 524, 529}
ATTEMPTS = 5
TRACE = Callable[[dict[str, Any]], None]


def require_key() -> str:
    key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not key:
        raise FatalModelError("OPENROUTER_API_KEY is not set. Copy .env.example to .env and add your key.")
    if not re.fullmatch(r"[!-~]+", key):
        raise FatalModelError(
            "OPENROUTER_API_KEY contains spaces or unusual characters. Copy the key again, without anything around it."
        )
    return key


class EmptyAnswer(ValueError):
    """The model answered with nothing, for example because it reached its length limit."""

    def __init__(self, problem: str, reply: ModelReply) -> None:
        super().__init__(problem)
        self.reply = reply


class OpenRouterClient:
    def __init__(
        self,
        spending: Spending,
        trace: TRACE,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
        fail_first: int = 0,
    ) -> None:
        self._key = require_key()
        self.spending, self.trace, self.sleep, self.fail_first = spending, trace, sleep, fail_first
        self.http = httpx.Client(transport=transport, timeout=httpx.Timeout(150, connect=15), follow_redirects=False)

    def ask(self, request: ModelRequest) -> ModelReply:
        info = require_allowed(request.model)
        body = self._body(request, info.max_input_usd, info.max_output_usd)
        length = len(request.system) + len(request.text) + sum(len(str(m.get("content"))) for m in request.history)
        length += len(str(request.schema or ""))
        worst = worst_case_usd(request.model, length, len(request.images), request.max_output)
        error = ""
        for attempt in range(1, ATTEMPTS + 1):
            self.spending.reserve(worst)
            started = time.monotonic()
            wait = None
            try:
                response = self._send(body)
                if response.status_code == 200:
                    reply = self._read(request, response.json(), time.monotonic() - started)
                    self._note(request, attempt, "ok", reply)
                    return reply
                error = f"HTTP {response.status_code}: {clean(response.text)[:300]}"
                if response.status_code not in RETRY:
                    self._note(request, attempt, error, None, time.monotonic() - started)
                    self.spending.settle(0, 0)
                    raise FatalModelError(self._explain(response.status_code, error))
                wait = _retry_after(response)
            except EmptyAnswer as empty:  # It gave nothing, but it was paid for, so the trace shows its cost.
                error = str(empty)
                self._note(request, attempt, error, empty.reply)
                self.sleep(1)
                continue
            except (httpx.HTTPError, ValueError, LookupError, TypeError, AttributeError) as problem:
                error = _in_words(problem)
            self.spending.settle(0, 0)
            self._note(request, attempt, error, None, time.monotonic() - started)
            if attempt < ATTEMPTS:
                self.sleep(wait if wait is not None else min(30, 2**attempt) * random.uniform(0.5, 1.0))
        raise ModelError(f"{request.model} did not answer after {ATTEMPTS} attempts. Last problem: {error}")

    def _send(self, body: dict[str, Any]) -> httpx.Response:
        if self.fail_first > 0:  # The `api` injected fault.
            self.fail_first -= 1
            return httpx.Response(429, headers={"Retry-After": "1"}, text="injected fault: rate limit exceeded")
        return self.http.post(URL, json=body, headers={"Authorization": f"Bearer {self._key}"})

    def _body(self, r: ModelRequest, price_in: float, price_out: float) -> dict[str, Any]:
        content: Any = r.text
        if r.images:
            content = [{"type": "text", "text": r.text}]
            for name, png in r.images.items():
                url = "data:image/png;base64," + base64.b64encode(png).decode()
                content += [{"type": "text", "text": f"View: {name}"}, {"type": "image_url", "image_url": {"url": url}}]
        body: dict[str, Any] = {
            "model": r.model,
            "messages": [{"role": "system", "content": r.system}, *r.history, {"role": "user", "content": content}],
            "max_tokens": r.max_output,
            "temperature": r.temperature,
            "usage": {"include": True},
            "reasoning": {"effort": "low"} if r.thinking else {"enabled": False},
            "provider": {
                "data_collection": "deny",
                "zdr": True,
                "require_parameters": True,
                "max_price": {"prompt": price_in, "completion": price_out},
            },
        }
        if r.schema:
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "answer", "strict": True, "schema": r.schema},
            }
        return body

    def _read(self, request: ModelRequest, data: dict[str, Any], seconds: float) -> ModelReply:
        if "error" in data:
            raise ValueError(f"provider error: {str(data['error'])[:200]}")
        choice = data["choices"][0]
        usage = data.get("usage") or {}
        tokens_in, tokens_out = int(usage.get("prompt_tokens") or 0), int(usage.get("completion_tokens") or 0)
        cost = float(usage.get("cost") or 0)
        self.spending.settle(cost, tokens_in + tokens_out)
        answered = str(data.get("model") or "")
        if not answered:
            raise ValueError("the answer does not say which model wrote it")
        if not same_model(request.model, answered):
            raise FatalModelError(f"asked for {request.model}, but {clean(answered)} answered")
        text = choice["message"].get("content") or ""
        if not text.strip():
            problem = f"empty answer (finish reason: {choice.get('finish_reason')})"
            raise EmptyAnswer(problem, ModelReply("", answered, tokens_in, tokens_out, cost, seconds))
        return ModelReply(text, answered, tokens_in, tokens_out, cost, seconds)

    def _note(self, r: ModelRequest, attempt: int, result: str, reply: ModelReply | None, seconds: float = 0.0) -> None:
        self.trace(
            {
                "agent": r.agent,
                "model": r.model,
                "reason": r.reason,
                "attempt": attempt,
                "result": result,
                "tokens_in": reply.tokens_in if reply else 0,
                "tokens_out": reply.tokens_out if reply else 0,
                "cost_usd": reply.cost_usd if reply else 0.0,
                "seconds": round(reply.seconds if reply else seconds, 2),
                "images": list(r.images),
                "reply": reply.text if reply else "",
            }
        )

    @staticmethod
    def _explain(status: int, error: str) -> str:
        return {
            401: "The API key was refused. Check OPENROUTER_API_KEY.",
            402: "The API key has no credit left. Add credit, then use `scene-builder resume`.",
            404: f"No provider offers this model with the privacy settings that are used. {error}",
            403: f"The request was forbidden. {error}",
        }.get(status, error)


def _in_words(problem: Exception) -> str:
    detail = clean(f"{type(problem).__name__}: {problem}")[:300]
    if isinstance(problem, httpx.TimeoutException):
        return f"no answer in time. The service is slow or the connection is bad ({detail})"
    if isinstance(problem, httpx.TransportError):
        return f"no connection to openrouter.ai. Check your internet connection ({detail})"
    return f"the answer could not be read ({detail})"


def _retry_after(response: httpx.Response) -> float | None:
    try:
        return min(60.0, max(0.0, float(response.headers["Retry-After"])))
    except (KeyError, ValueError):
        return None
