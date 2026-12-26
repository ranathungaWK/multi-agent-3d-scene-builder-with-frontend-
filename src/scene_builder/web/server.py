"""The local web server. Start it with `scene-builder-web`, then use the app in the browser."""

from __future__ import annotations

import argparse
import os
import threading
import webbrowser
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Literal

import uvicorn
import yaml
from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from ..model_client.secret_filter import clean
from ..sandbox.docker_sandbox import build_image
from ..sandbox.safety_probes import choose_sandbox
from ..sandbox.sandbox_interface import SandboxUnavailable
from ..settings import Settings, load_env_file
from . import run_reader
from .request_guard import REPORT_POLICY, guard
from .run_manager import Busy, RunManager

STATIC = Path(__file__).parent / "static"
TYPES = {".stl": "model/stl", ".md": "text/plain", ".jsonl": "text/plain", ".html": "text/html"}


class NewRun(BaseModel):
    """What the start form sends."""

    model_config = ConfigDict(extra="forbid")
    prompt: str = Field(min_length=1, max_length=2000, pattern=r"\S")
    name: str | None = Field(default=None, max_length=80)
    edit_of: str | None = Field(default=None, max_length=80)
    setup: Literal["full", "no_vision", "single"] = "full"
    fault: Literal["float", "tear", "missing", "api"] | None = None
    max_cost: float | None = Field(default=None, gt=0, le=5)
    max_steps: int | None = Field(default=None, ge=1, le=200)


class Again(BaseModel):
    model_config = ConfigDict(extra="forbid")
    max_cost: float | None = Field(default=None, gt=0, le=5)


class Sandboxes:
    """Remembers the result of the sandbox test, because the test takes a few seconds."""

    def __init__(self, check: Any = choose_sandbox) -> None:
        self.check, self.lock = check, threading.Lock()
        self.result: dict[str, Any] | None = None

    def test(self, again: bool = False) -> dict[str, Any]:
        with self.lock:
            if self.result is None or again:
                try:
                    self.result = {"ready": True, "name": self.check().name, "problem": ""}
                except SandboxUnavailable as error:
                    self.result = {"ready": False, "name": "", "problem": str(error)}
            return self.result


def key_is_set() -> bool:
    """True if a key was added, also after the server started. The key itself is never sent to the browser."""
    if not os.environ.get("OPENROUTER_API_KEY", "").strip():
        os.environ.pop("OPENROUTER_API_KEY", None)
        load_env_file()
    return bool(os.environ.get("OPENROUTER_API_KEY", "").strip())


def create_app(
    settings: Settings | None = None,
    command: list[str] | None = None,
    sandboxes: Sandboxes | None = None,
    project: Path = Path("."),
) -> FastAPI:
    """The command and the sandbox test can be replaced, so the whole app can be tested offline."""
    settings, sandboxes = settings or Settings(), sandboxes or Sandboxes()
    runs = RunManager(settings.runs_dir, command)

    @asynccontextmanager
    async def life(_: FastAPI) -> AsyncIterator[None]:
        yield
        runs.stop_all()  # Their progress is saved, so they can be resumed.

    app = FastAPI(title="Scene Builder", docs_url=None, redoc_url=None, openapi_url=None, lifespan=life)
    app.middleware("http")(guard)

    @app.exception_handler(run_reader.NotFound)
    async def not_found(_: Request, error: Exception) -> Response:
        return JSONResponse({"detail": str(error)}, 404)

    @app.exception_handler(Busy)
    async def busy(_: Request, error: Exception) -> Response:
        return JSONResponse({"detail": str(error)}, 409)

    @app.exception_handler(ValueError)
    async def wrong(_: Request, error: Exception) -> Response:
        return JSONResponse({"detail": clean(str(error))}, 400)

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, error: Exception) -> Response:
        assert isinstance(error, RequestValidationError)
        first = error.errors()[0]
        return JSONResponse({"detail": f"{first['loc'][-1]}: {first['msg']}"}, 422)

    # What the program can do -----------------------------------------------------------------------------------

    @app.get("/api/status")
    def status() -> dict[str, Any]:
        """Quick facts. The sandbox is null until it was tested."""
        return {
            "key": key_is_set(), "sandbox": sandboxes.result, "models": settings.models.model_dump(),
            "limits": {"cost_usd": settings.limits.cost_usd, "steps": settings.limits.steps},
        }  # fmt: skip

    @app.post("/api/sandbox/test")
    def test_sandbox() -> dict[str, Any]:
        return sandboxes.test(again=True)

    @app.post("/api/sandbox/docker")
    def set_up_docker() -> dict[str, Any]:
        try:
            if build_image() != 0:
                raise ValueError("Docker could not build the sandbox. The terminal shows why")
        except SandboxUnavailable as error:
            raise ValueError(str(error)) from error
        return sandboxes.test(again=True)

    @app.get("/api/examples")
    def examples() -> list[dict[str, Any]]:
        path = project / "examples" / "test_prompts.yaml"
        rows = yaml.safe_load(path.read_text("utf-8")) if path.is_file() else []
        return [{"id": r["id"], "text": r["text"], "edit_of": r.get("edit")} for r in rows]

    @app.get("/api/comparison")
    def comparison() -> dict[str, Any]:
        found = run_reader.read_comparison(project / "comparison" / "raw_results.csv")
        return {**found, "picture": (project / "docs" / "images" / "gatehouses.png").is_file()}

    @app.get("/api/comparison/gatehouses.png")
    def gatehouses() -> Response:
        path = project / "docs" / "images" / "gatehouses.png"
        if not path.is_file():
            raise run_reader.NotFound("this picture does not exist")
        return FileResponse(path)

    # Runs -----------------------------------------------------------------------------------------------------

    @app.get("/api/runs")
    def all_runs() -> list[dict[str, Any]]:
        return run_reader.list_runs(settings.runs_dir, runs.jobs)

    @app.post("/api/runs", status_code=201)
    def start(new: NewRun) -> dict[str, str]:
        if new.edit_of:
            if runs.is_running(new.edit_of):
                raise Busy("wait until this scene is finished before you change it")
            run_reader.read_run(settings.runs_dir, new.edit_of, None)
        return {"name": runs.start(**{**new.model_dump(), "prompt": new.prompt.strip(), "name": new.name or None})}

    @app.get("/api/runs/{name}")
    def one_run(name: str) -> dict[str, Any]:
        return run_reader.read_run(settings.runs_dir, name, runs.jobs.get(name))

    @app.get("/api/runs/{name}/calls")
    def calls(name: str) -> list[dict[str, Any]]:
        return run_reader.read_calls(settings.runs_dir, name)

    @app.post("/api/runs/{name}/stop")
    def stop(name: str) -> dict[str, str]:
        runs.stop(name)
        return {"name": name}

    @app.post("/api/runs/{name}/resume")
    def resume(name: str, again: Again) -> dict[str, str]:
        found = run_reader.read_run(settings.runs_dir, name, runs.jobs.get(name))
        if found["status"] != "paused":
            raise Busy("only a paused scene can be resumed")
        runs.resume(name, found["prompt"], again.max_cost)
        return {"name": name}

    @app.get("/api/runs/{name}/parts/{part}.stl")
    def part(name: str, part: str, v: str = "") -> Response:
        return Response(run_reader.part_of(settings.runs_dir, name, part, v), media_type="model/stl")

    @app.get("/api/runs/{name}/files/{file:path}")
    def result_file(name: str, file: str, download: bool = False) -> Response:
        path = run_reader.file_of(settings.runs_dir, name, file)
        response = FileResponse(path, media_type=TYPES.get(path.suffix))
        if path.suffix == ".html":
            response.headers["Content-Security-Policy"] = REPORT_POLICY
        if download:
            response.headers["Content-Disposition"] = f'attachment; filename="{name}_{path.name}"'
        return response

    app.mount("/", StaticFiles(directory=STATIC, html=True))
    return app


def main() -> None:
    parser = argparse.ArgumentParser(prog="scene-builder-web", description="Opens the Scene Builder in your browser.")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--runs-dir", type=Path, default=Path("runs"), help="folder for results")
    parser.add_argument("--no-browser", action="store_true", help="do not open the browser")
    a = parser.parse_args()
    load_env_file()
    address = f"http://127.0.0.1:{a.port}"
    print(f"Scene Builder is ready at {address}\nPress Ctrl+C to stop. Unfinished scenes can be resumed later.")
    if not a.no_browser:
        threading.Timer(1.0, webbrowser.open, [address]).start()
    # Only this computer can reach the server. There is no option for other computers, because there is no login.
    uvicorn.run(create_app(Settings(runs_dir=a.runs_dir)), host="127.0.0.1", port=a.port, log_level="warning")


if __name__ == "__main__":
    main()
