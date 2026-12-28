"""Checks that everything the assignment asks for is present, by measuring the saved STL files again."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import yaml

from scene_builder.checks.round_trip import check_round_trip

RUN_FILES = ("scene.stl", "checks.json", "trace.jsonl", "report.md", "report.html")
FILES = ("README.md", "LICENCES.md", "docs/DESIGN_NOTE.pdf", "docs/ARCHITECTURE.md", "docs/COMPARISON.md",
         "scripts/run_comparison.py",
         "comparison/results_table.md", "comparison/raw_results.csv")  # fmt: skip


def check_run(folder: Path) -> list[str]:
    out = [f"{folder}/{f} is missing" for f in RUN_FILES if not (folder / f).exists()]
    if out:
        return out
    result = check_round_trip(folder / "scene.stl")
    if not result.passed:
        out.append(f"{folder}: {result.line()}")
    if not json.loads((folder / "checks.json").read_text())["all_checks_passed"]:
        out.append(f"{folder}: something still fails, see report.md")
    if not list((folder / "images").glob("*.png")) or not list((folder / "objects").glob("*.stl")):
        out.append(f"{folder}: images or objects are missing")
    calls = [json.loads(x) for x in (folder / "trace.jsonl").read_text().splitlines()]
    if not all(c["reason"] and {"tokens_in", "tokens_out", "cost_usd", "seconds"} <= set(c) for c in calls):
        out.append(f"{folder}: the trace is not complete")
    if len({c["model"] for c in calls}) < 2:
        out.append(f"{folder}: fewer than two models were used")
    return out


def main() -> None:
    names = [p["name"] for p in yaml.safe_load(Path("examples/test_prompts.yaml").read_text("utf-8"))]
    problems = [f"{f} is missing" for f in FILES if not Path(f).exists()]
    for name in [*names, "fault_float", "fault_tear", "fault_missing", "fault_api"]:
        problems += check_run(Path("runs") / name)
    first, second = Path("runs/prompt_4_living_room/objects"), Path("runs/prompt_8_edit/objects")
    for name in ("sofa", "coffee_table"):
        if (first / f"{name}.stl").read_bytes() != (second / f"{name}.stl").read_bytes():
            problems.append(f"prompt 8 changed {name}.stl")
    if len(list(Path("comparison/runs").glob("*/score.json"))) != 54:
        problems.append("the comparison does not have 54 runs")
    history = subprocess.run(["git", "log", "-p", "--all"], capture_output=True, text=True, errors="ignore").stdout
    if re.search(r"sk-or-v1-[0-9a-f]{64}", history):
        problems.append("an API key is in the Git history")
    print("\n".join(f"PROBLEM  {p}" for p in problems) or "Everything is present and every saved scene passes.")
    sys.exit(bool(problems))


if __name__ == "__main__":
    main()
