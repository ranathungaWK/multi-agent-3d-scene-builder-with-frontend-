"""Turns the saved files of a run into the data that the pages show. Only reads, never writes."""

from __future__ import annotations

import csv
import json
import re
import statistics
from pathlib import Path
from typing import Any

from ..contracts.run_state import RunState
from ..contracts.scene_plan import BASE
from ..geometry.meshes import base_plate
from ..geometry.stl_files import stl_bytes
from ..reporting.trace import read_trace
from ..storage.run_files import read_state
from ..storage.safe_paths import inside, safe_name
from .run_manager import Job

DOWNLOADS = re.compile(
    r"^(scene\.stl|report\.(html|md)|checks\.json|scene_plan\.json|trace\.jsonl|objects/[a-z][a-z0-9_]{0,39}\.stl"
    r"|images/[a-z0-9_]{1,120}\.png)$"
)

# Graphite, white and greys, with a few warm accents. Only for the pages: the vision model sees stronger colours.
COLOURS = (
    "#3a3a3e", "#f1f1ef", "#ee6a45", "#a7a8ae", "#d9b04c", "#6d7787", "#cdbfa9", "#9b4b35", "#c9ced6", "#7f7a55",
    "#e7a58c", "#56606e",
)  # fmt: skip
HASH = re.compile(r"^[0-9a-f]{64}$")


class NotFound(LookupError):
    pass


def folder_of(runs_dir: Path, name: str) -> Path:
    try:
        return inside(runs_dir, safe_name(name))
    except ValueError as error:
        raise NotFound("there is no scene with this name") from error


def file_of(runs_dir: Path, name: str, file: str) -> Path:
    """A saved file, only if it is one of the known results."""
    if not DOWNLOADS.match(file):
        raise NotFound("this file is not available")
    path = inside(folder_of(runs_dir, name), file)
    if not path.is_file():
        raise NotFound("this file does not exist yet")
    return path


def part_of(runs_dir: Path, name: str, part: str, version: str = "") -> bytes:
    """The STL of one object, also while the run is still working.

    The version is the hash of the file. With it, the page gets the object it was told about, even if the program
    has decided in the meantime to build that object again.
    """
    folder = folder_of(runs_dir, name)
    known = folder / "store" / f"{version}.stl"
    if HASH.match(version) and known.is_file():
        return known.read_bytes()
    state = read_state(folder)
    if state and state.plan and part == BASE and state.plan.base:
        base = state.plan.base
        return stl_bytes(base_plate(base.width, base.depth, base.thickness))
    if state and part in state.builds and state.builds[part].status == "built":
        for path in (folder / "store" / f"{state.builds[part].file_hash}.stl", folder / "objects" / f"{part}.stl"):
            if path.is_file():
                return path.read_bytes()
    raise NotFound("this object is not built yet")


def _saved_summary(folder: Path) -> dict[str, Any]:
    path = folder / "checks.json"
    return json.loads(path.read_text("utf-8")) if path.is_file() else {}


def _status(state: RunState | None, saved: dict[str, Any], job: Job | None) -> str:
    if job and job.running:
        return "working"
    if state is None:
        return "not_started"
    if not state.finished:
        return "paused"
    if state.answer:
        return "answered"  # The text was a question or not understandable, so nothing was built.
    return "passed" if saved.get("all_checks_passed") else "incomplete"


def _picture(folder: Path) -> str | None:
    pictures = sorted((folder / "images").glob("scene_*_front_right.png"))
    return f"images/{pictures[-1].name}" if pictures else None


def list_runs(runs_dir: Path, jobs: dict[str, Job]) -> list[dict[str, Any]]:
    """Newest first. Runs that have not saved anything yet come from the list of processes."""
    rows = []
    names = {p.parent.name for p in runs_dir.glob("*/journal.sqlite")} | set(jobs)
    for name in names:
        folder, job = folder_of(runs_dir, name), jobs.get(name)
        state, saved = read_state(folder), _saved_summary(folder)
        journal = folder / "journal.sqlite"
        rows.append({
            "name": name,
            "prompt": state.prompt if state else job.prompt if job else name,
            "edit": state.edit_text if state else None,
            "fault": state.fault if state else None,
            "status": _status(state, saved, job),
            "picture": _picture(folder),
            "changed": journal.stat().st_mtime if journal.exists() else job.started if job else 0,
        })  # fmt: skip
    return sorted(rows, key=lambda r: (-r["changed"], r["name"]))


def read_run(runs_dir: Path, name: str, job: Job | None) -> dict[str, Any]:
    """Everything the scene page shows, except the model calls."""
    folder = folder_of(runs_dir, name)
    state = read_state(folder)
    if state is None and job is None:
        raise NotFound("there is no scene with this name")
    saved = _saved_summary(folder)
    error = job.error if job and not job.running else ""
    common = {
        "name": name, "status": _status(state, saved, job), "error": error, "activity": job.activity if job else {},
        "started": job.started if job else None,
    }  # fmt: skip
    if state is None:
        words = {"edit": job.prompt, "edit_of": job.edit_of} if job and job.edit_of else {"edit": None, "edit_of": None}
        prompt = job.prompt if job and not job.edit_of else ""
        return {**common, **words, "prompt": prompt, "steps": [], "parts": [], "checks": [], "images": []}
    plan, scene = state.plan, state.best if state.finished else state.scene or state.best
    checks = saved["checks"] if state.finished and saved else [c.model_dump() for c in scene.checks] if scene else []
    spots = {p.object: p for p in (scene.placements if scene else state.placements)}
    parts: list[dict[str, Any]] = []
    if plan and plan.base:
        size = [plan.base.width, plan.base.depth, plan.base.thickness]
        parts.append(
            {"name": BASE, "status": "built", "size": size, "version": "-".join(map(str, size)), "place": [0, 0, 0, 0]}
        )
    for item in plan.objects if plan else []:
        build, spot = state.builds.get(item.name), spots.get(item.name)
        parts.append({
            "name": item.name, "method": item.method, "description": item.description, "size": item.size_mm.as_list(),
            "status": build.status if build else "waiting", "version": build.file_hash if build else "",
            "error": build.error if build else "",
            "place": [spot.x, spot.y, spot.z, spot.rotation_deg] if spot else None,
        })  # fmt: skip
    _colour(parts, ([BASE] if plan and plan.base else []) + list(spots))
    return {
        **common,
        "answer": state.answer, "understood": state.english_edit if state.edit_text else state.english_prompt,
        "prompt": state.prompt, "edit": state.edit_text, "edit_of": state.edit_of, "setup": state.setup,
        "fault": state.fault, "stop_reason": state.stop_reason, "parts": parts, "checks": checks,
        "steps": [s.model_dump() for s in state.steps], "images": _images(folder),
        "conflicts": [c.model_dump(include={"problem", "change", "rejected_option"}) for c in plan.conflicts]
        if plan else [],
        "assumptions": plan.assumptions if plan else [],
        "still_failing": state.still_failing,
        "remarks": [f"{f.object}: {f.problem}" for f in state.reported_faults],
        "unchanged": saved.get("unchanged_since_edited_run") if state.finished else None,
        "cost_usd": state.cost_usd, "tokens": state.tokens, "seconds": state.seconds,
        "revision_rounds": state.revision_rounds,
        "model_calls": len(read_trace(folder / "trace.jsonl")),
        "files": [f for f in ("scene.stl", "report.html", "report.md", "checks.json", "scene_plan.json", "trace.jsonl")
                  if (folder / f).is_file()],
    }  # fmt: skip


def _colour(parts: list[dict[str, Any]], order: list[str]) -> None:
    order = order + [p["name"] for p in parts if p["name"] not in order]
    for part in parts:
        part["colour"] = COLOURS[order.index(part["name"]) % len(COLOURS)]


def _images(folder: Path) -> list[dict[str, Any]]:
    """The pictures the vision model saw, grouped by scene version."""
    rounds: dict[int, list[dict[str, str]]] = {}
    for path in sorted((folder / "images").glob("scene_*.png")):
        number, view = path.stem[6:8], path.stem[9:]
        if number.isdigit():
            rounds.setdefault(int(number), []).append({"file": f"images/{path.name}", "view": view.replace("_", " ")})
    return [{"version": number, "images": images} for number, images in rounds.items()]


def read_calls(runs_dir: Path, name: str) -> list[dict[str, Any]]:
    keys = ("time", "agent", "model", "reason", "result", "tokens_in", "tokens_out", "cost_usd", "seconds")
    return [{k: call.get(k) for k in keys} for call in read_trace(folder_of(runs_dir, name) / "trace.jsonl")]


def read_comparison(table: Path) -> dict[str, Any]:
    """The 54 comparison runs, summed up per setup and per prompt."""
    if not table.is_file():
        return {"setups": []}
    with open(table, encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))

    def summed(group: list[dict[str, str]]) -> dict[str, Any]:
        return {
            "runs": len(group),
            "correct": sum(r["correct"] == "True" for r in group),
            "share": sum(int(r["passed"]) for r in group) / max(1, sum(int(r["total"]) for r in group)),
            "visual_faults": sum(int(r["visual_faults"] or 0) > 0 for r in group),
            "revision_rounds": statistics.mean(float(r["revision_rounds"]) for r in group),
            "cost_usd": statistics.mean(float(r["cost_usd"]) for r in group),
            "seconds": statistics.mean(float(r["seconds"]) for r in group),
        }

    setups = []
    for key in dict.fromkeys(r["setup"] for r in rows):
        mine = [r for r in rows if r["setup"] == key]
        prompts = {p: summed([r for r in mine if r["prompt"] == p]) for p in dict.fromkeys(r["prompt"] for r in mine)}
        setups.append({"setup": key, **summed(mine), "prompts": prompts})
    return {"setups": setups}
