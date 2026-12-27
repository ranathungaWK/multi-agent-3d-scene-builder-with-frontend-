"""Starts, stops and resumes runs. Each run is its own process, so it can be stopped at any moment and resumed."""

from __future__ import annotations

import os
import re
import signal
import subprocess
import sys
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path

from ..storage.safe_paths import inside, name_from_prompt, safe_name

COMMAND = [sys.executable, "-m", "scene_builder.main"]
MOST_AT_ONCE = 2
REASON_LENGTH = 110  # The program prints only the start of a longer reason.
STEP = re.compile(r"^Step\s+(\d+)\s+(\w+)\s*(\w*)\s*\|\s*(.*)$")


class Busy(RuntimeError):
    """The run cannot be started or changed right now."""


@dataclass
class Job:
    name: str
    prompt: str
    process: subprocess.Popen[str]
    edit_of: str | None = None
    started: float = field(default_factory=time.time)
    lines: deque[str] = field(default_factory=lambda: deque(maxlen=200))
    activity: dict[str, str | int] = field(default_factory=dict)
    error: str = ""
    stopped: bool = False

    @property
    def running(self) -> bool:
        return self.process.poll() is None


class RunManager:
    def __init__(self, runs_dir: Path, command: list[str] | None = None) -> None:
        self.runs_dir, self.command = runs_dir, command or COMMAND
        self.jobs: dict[str, Job] = {}
        self.lock = threading.Lock()

    def new_name(self, prompt: str, wanted: str | None) -> str:
        if wanted:
            name = safe_name(wanted)
            if inside(self.runs_dir, name).exists() or self.is_running(name):
                raise Busy(f"a scene named '{name}' already exists")
            return name
        base = f"{name_from_prompt(prompt)}_{time.strftime('%Y%m%d_%H%M%S')}"
        name, number = base, 2
        while inside(self.runs_dir, name).exists() or name in self.jobs:
            name, number = f"{base}_{number}", number + 1
        return name

    def start(
        self, prompt: str, name: str | None = None, edit_of: str | None = None, setup: str = "full",
        fault: str | None = None, max_cost: float | None = None, max_steps: int | None = None,
    ) -> str:  # fmt: skip
        with self.lock:
            self._room()
            name = self.new_name(prompt, name)
            words = ["run", "--name", name, "--setup", setup]
            words += ["--edit", safe_name(edit_of)] if edit_of else []
            words += ["--inject-fault", fault] if fault else []
            words += ["--max-cost", str(max_cost)] if max_cost is not None else []
            words += ["--max-steps", str(max_steps)] if max_steps is not None else []
            self._launch(
                name, prompt, [*words, "--", prompt], edit_of
            )  # After "--" a prompt can never be read as an option.
            return name

    def resume(self, name: str, prompt: str, max_cost: float | None = None) -> None:
        with self.lock:
            if self.is_running(name):
                raise Busy("this scene is already being built")
            self._room()
            words = ["resume", "--max-cost", str(max_cost)] if max_cost is not None else ["resume"]
            self._launch(name, prompt, [*words, "--", safe_name(name)])

    def stop(self, name: str) -> None:
        """Ends the process at once. The last finished step is saved, so the run can be resumed."""
        job = self.jobs.get(name)
        if job is None or not job.running:
            raise Busy("this scene is not being built")
        job.stopped = True
        _end(job.process)

    def stop_all(self) -> None:
        for job in self.jobs.values():
            if job.running:
                job.stopped = True
                _end(job.process)

    def is_running(self, name: str) -> bool:
        return name in self.jobs and self.jobs[name].running

    def _room(self) -> None:
        if sum(job.running for job in self.jobs.values()) >= MOST_AT_ONCE:
            raise Busy(f"{MOST_AT_ONCE} scenes are already being built. Wait for one or stop it")

    def _launch(self, name: str, prompt: str, words: list[str], edit_of: str | None = None) -> None:
        process = subprocess.Popen(
            [*self.command, "--runs-dir", str(self.runs_dir), *words],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
            errors="replace", env={**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"},
            start_new_session=True,
        )  # fmt: skip
        job = self.jobs[name] = Job(name, prompt, process, edit_of)
        threading.Thread(target=_listen, args=(job,), daemon=True).start()


def _listen(job: Job) -> None:
    """Reads what the run prints: the step it is working on, and the error if it cannot go on."""
    assert job.process.stdout
    for line in job.process.stdout:
        text = line.rstrip()
        job.lines.append(text)
        step = STEP.match(text)
        if step:
            reason = step[4] + ("..." if len(step[4]) >= REASON_LENGTH else "")
            job.activity = {"step": int(step[1]), "agent": step[2], "target": step[3], "reason": reason}
        elif text.startswith("Error: "):
            job.error = text.removeprefix("Error: ")
    code = job.process.wait()
    job.activity = {}
    if code not in (0, 1, 3) and not job.error and not job.stopped:
        job.error = next((x for x in reversed(job.lines) if x.strip()), "the run ended without a message")[:300]


def _end(process: subprocess.Popen[str]) -> None:
    try:
        if hasattr(os, "killpg"):
            os.killpg(process.pid, signal.SIGKILL)  # Also ends the sandbox and anything else the run started.
        else:
            process.kill()
    except ProcessLookupError:
        pass
    process.wait(timeout=10)
