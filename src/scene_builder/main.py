"""The command you run: `scene-builder run "a prompt"`."""

from __future__ import annotations

import argparse
import math
import shutil
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .agents.common import MAX_PROMPT
from .contracts.run_state import RunState
from .model_client.client_interface import ModelClient, ModelError
from .model_client.openrouter import OpenRouterClient, require_key
from .model_client.secret_filter import clean, clean_all
from .model_client.spending import Spending
from .orchestration.fault_injection import FAULTS
from .orchestration.run_controller import RunController, still_failing
from .orchestration.single_agent_runner import SingleAgentRunner
from .orchestration.workshop import Workshop
from .reporting.report import file_hash, save_results
from .reporting.trace import trace_writer
from .sandbox.docker_sandbox import build_image
from .sandbox.safety_probes import choose_sandbox
from .sandbox.sandbox_interface import Sandbox, SandboxUnavailable
from .settings import Settings, load_env_file
from .storage.run_journal import RunJournal
from .storage.safe_paths import inside, name_from_prompt, safe_name


def start_state(settings: Settings, prompt: str, setup: str, fault: str | None, edit_of: str | None) -> RunState:
    if not prompt.strip():
        raise ValueError("the prompt is empty")
    if len(prompt) > MAX_PROMPT:
        raise ValueError(f"the prompt has {len(prompt)} characters, but at most {MAX_PROMPT} are read. Shorten it")
    if not edit_of:
        return RunState(prompt=prompt, setup=setup, fault=fault)  # type: ignore[arg-type]
    old_folder = inside(settings.runs_dir, safe_name(edit_of))
    if not (old_folder / "journal.sqlite").exists():
        raise ValueError(f"there is no run named '{edit_of}'")
    journal = RunJournal(old_folder / "journal.sqlite")
    old = journal.load()
    journal.close()
    if old is None or old.plan is None or old.best is None:
        raise ValueError(f"run '{edit_of}' has no finished scene to edit")
    files = {n: b.file_hash for n, b in old.builds.items() if b.status == "built"}
    for name, digest in files.items():
        if file_hash(old_folder / "objects" / f"{name}.stl") != digest:
            raise ValueError(f"{name}.stl in '{edit_of}' was changed after the run")
    for build in old.builds.values():
        build.attempts = build.critic_rounds = 0
    return RunState(
        prompt=old.prompt, english_prompt=old.english_prompt,
        setup=setup, fault=fault, edit_text=prompt, edit_of=edit_of, plan=old.plan,  # type: ignore[arg-type]
        old_plan=old.plan, old_placements=old.best.placements, old_files=files,
        old_sources={n: b.source for n, b in old.builds.items()}, builds=old.builds, locked=old.plan.names(),
    )  # fmt: skip


def execute(
    folder: Path,
    state: RunState,
    settings: Settings,
    sandbox: Sandbox | None = None,
    client: ModelClient | None = None,
    say: Any = print,
) -> dict[str, Any]:
    """Runs or resumes one scene and saves all results. The client can be replaced for offline tests."""
    if client is None:
        require_key()
    sandbox = sandbox or choose_sandbox()  # Both are tested before anything is written.
    folder.mkdir(parents=True, exist_ok=True)
    journal = RunJournal(folder / "journal.sqlite")
    trace = trace_writer(folder / "trace.jsonl", clean_all)
    spent, tokens = journal.spent()
    spending = Spending(settings.limits.cost_usd, settings.limits.tokens, spent, tokens, journal)
    if client is None:
        first = 2 if state.fault == "api" and not state.fault_done else 0
        state.fault_done = state.fault_done or bool(first)
        client = OpenRouterClient(spending, trace, fail_first=first)
    shop = Workshop(folder, state, sandbox, settings.sandbox_seconds)
    if state.edit_of:
        for name, digest in state.old_files.items():
            if not shop.store.path(digest).exists():
                shop.store.folder.mkdir(parents=True, exist_ok=True)
                source = inside(settings.runs_dir, state.edit_of, "objects", f"{name}.stl")
                shutil.copyfile(source, shop.store.path(digest))
    kind = SingleAgentRunner if state.setup == "single" else RunController
    runner = kind(state, shop, client, journal, settings, spending, lambda text: say(clean(text)))
    journal.save(state, "start")
    try:
        runner.run()
    except ModelError:
        shop.salvage()
        state.still_failing = still_failing(state)
        state.stop_reason = "the model service could not be reached: use resume"
        save_results(folder, state, shop.store)
        raise
    finally:
        journal.close()
    if state.answer:  # A question or random letters: there is an answer, but no scene.
        return {"answer": state.answer, "cost_usd": state.cost_usd}
    summary = save_results(folder, state, shop.store)
    shutil.rmtree(folder / "work", ignore_errors=True)
    return summary


def positive(kind: type) -> Callable[[str], Any]:
    """For limits: refuses zero, negative numbers and "nan", which would silently switch a limit off."""

    def read(text: str) -> Any:
        try:
            value = kind(text)
        except ValueError:
            value = 0
        if not 0 < value < math.inf:
            raise argparse.ArgumentTypeError(f"'{text}' must be a {'whole ' if kind is int else ''}number above 0")
        return value

    return read


def _show(folder: Path, summary: dict[str, Any]) -> int:
    if "answer" in summary:
        print(f"\nNothing was built. {summary['answer']}\nCost ${summary['cost_usd']:.4f}")
        return 3
    good = summary["all_checks_passed"]
    print(f"\n{'Every check passed' if good else 'Not everything passed'}: "
          f"{summary['checks_passed']} of {summary['checks_total']} checks")  # fmt: skip
    for line in summary["still_failing"]:
        print(f"  still failing: {line}")
    for line in summary["visual_remarks"]:
        print(f"  the critic still sees: {line}")
    print(f"Cost ${summary['cost_usd']:.4f}, {summary['model_calls']} model calls, {summary['seconds']:.0f} seconds")
    if (folder / "scene.stl").exists():
        print(f"Scene:  {folder / 'scene.stl'}")
    print(f"Report: {folder / 'report.html'}")
    return 0 if good else 1


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="scene-builder", description="Turns a text prompt into one checked STL.")
    parser.add_argument("--runs-dir", type=Path, default=Path("runs"), help="folder for results")
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="build a scene from a prompt")
    run.add_argument("prompt", help="the scene, or the change when --edit is used")
    run.add_argument("--name", help="name of the run folder")
    run.add_argument("--edit", metavar="RUN", help="change the scene of an earlier run")
    run.add_argument("--inject-fault", choices=FAULTS, help="break the run on purpose")
    run.add_argument("--setup", choices=["full", "no_vision", "single"], default="full")
    run.add_argument("--max-cost", type=positive(float), help="cost limit for this run in US dollars")
    run.add_argument("--max-steps", type=positive(int), help="step limit for this run")
    again = commands.add_parser("resume", help="continue a run that was interrupted")
    again.add_argument("name")
    again.add_argument("--max-cost", type=positive(float), help="new cost limit in US dollars")
    commands.add_parser("setup-docker", help="build the Docker sandbox image once (macOS, Windows)")
    commands.add_parser("check-sandbox", help="test that AI-written code can be locked in safely")
    a = parser.parse_args(arguments)

    settings = Settings(runs_dir=a.runs_dir)
    if getattr(a, "max_cost", None) is not None:
        settings.limits.cost_usd = a.max_cost
    if getattr(a, "max_steps", None) is not None:
        settings.limits.steps = a.max_steps
    state, folder = None, None
    try:
        load_env_file()
        if a.command == "setup-docker":
            return build_image()
        if a.command == "check-sandbox":
            print(f"Safe sandbox found: {choose_sandbox().name}")
            return 0
        if a.command == "resume":
            folder = inside(settings.runs_dir, safe_name(a.name))
            if not (folder / "journal.sqlite").exists():
                raise ValueError(f"there is no run named '{a.name}'")
            journal = RunJournal(folder / "journal.sqlite")
            state = journal.load()
            journal.close()
            if state is None:
                raise ValueError("this run has no saved progress")
            if state.finished:
                raise ValueError("this run is already finished")
        else:
            state = start_state(settings, a.prompt, a.setup, a.inject_fault, a.edit)
            name = safe_name(a.name) if a.name else f"{name_from_prompt(a.prompt)}_{time.strftime('%Y%m%d_%H%M%S')}"
            folder = inside(settings.runs_dir, name)
            if (folder / "journal.sqlite").exists():
                raise ValueError(f"run '{name}' already exists: choose another --name or use resume")
        return _show(folder, execute(folder, state, settings))
    except (ModelError, SandboxUnavailable, ValueError, OSError) as error:
        print(f"Error: {clean(str(error))}", file=sys.stderr)
        if isinstance(error, ModelError) and folder is not None and (folder / "journal.sqlite").exists():
            print(
                f"The run is saved. When the problem is solved, continue with: scene-builder resume {folder.name}",
                file=sys.stderr,
            )
        return 2


if __name__ == "__main__":
    sys.exit(main())
