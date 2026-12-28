#!/usr/bin/env bash
# Runs every offline check at the same time and fails if one of them fails. Used before each commit and in CI.
set -u
cd "$(dirname "$0")/.."
logs=$(mktemp -d)
declare -A jobs
start() { local name=$1; shift; "$@" >"$logs/$name" 2>&1 & jobs[$name]=$!; }
start format uv run ruff format --check .
start lint uv run ruff check .
start types uv run mypy
start layers uv run lint-imports
start tests uv run pytest -q -n "${WORKERS:-4}" "$@"
bad=0
for name in format lint types layers tests; do
  if wait "${jobs[$name]}"; then echo "ok    $name  $(grep -E 'passed|no issues' "$logs/$name" | tail -n 1)"
  else echo "FAIL  $name"; tail -n 80 "$logs/$name"; bad=1; fi
done
rm -rf "$logs"
exit $bad
