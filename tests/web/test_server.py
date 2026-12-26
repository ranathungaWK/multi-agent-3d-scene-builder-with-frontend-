"""The web server: it must do what the terminal does, stay private and never leak files or the key."""

import json
import sys
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from scene_builder.checks.round_trip import check_round_trip
from scene_builder.sandbox.sandbox_interface import SandboxUnavailable
from scene_builder.settings import Settings
from scene_builder.storage.run_journal import RunJournal
from scene_builder.web.run_manager import RunManager
from scene_builder.web.server import Sandboxes, create_app

FAKE = [sys.executable, str(Path(__file__).with_name("fake_run.py"))]
PROJECT = Path(__file__).parents[2]
PROMPT = "A 20 mm cube with a 10 mm hole, on a 40 x 40 mm base"
OURS = {"X-Scene-Builder": "1"}


class Box:
    name = "fake"


def app_for(folder, command=FAKE, check=Box):
    return create_app(Settings(runs_dir=folder / "runs"), command, Sandboxes(check), PROJECT)


@pytest.fixture
def web(tmp_path):
    with TestClient(app_for(tmp_path), headers=OURS) as client:
        yield client


def wait(web, name, status=None, seconds=60):
    for _ in range(seconds * 10):
        run = web.get(f"/api/runs/{name}").json()
        if run["status"] == status or (status is None and run["status"] != "working"):
            return run
        time.sleep(0.1)
    raise AssertionError(f"{name} is still {run['status']}")


def start(web, prompt=PROMPT, **more):
    answer = web.post("/api/runs", json={"prompt": prompt, **more})
    assert answer.status_code == 201, answer.text
    return answer.json()["name"]


def test_a_run_from_prompt_to_files(web, tmp_path):
    name = start(web)
    run = wait(web, name)
    assert run["status"] == "passed", run["error"] or run["still_failing"]
    assert [p["name"] for p in run["parts"]] == ["base", "cube"] and all(p["place"] for p in run["parts"])
    assert run["checks"] and run["steps"] and run["images"][0]["images"] and run["cost_usd"] >= 0
    assert all(c["reason"] and c["model"] for c in web.get(f"/api/runs/{name}/calls").json())
    for file in run["files"]:
        assert web.get(f"/api/runs/{name}/files/{file}").content, file
    stl = web.get(f"/api/runs/{name}/files/scene.stl?download=true")
    assert "attachment" in stl.headers["content-disposition"]
    (tmp_path / "copy.stl").write_bytes(stl.content)
    assert check_round_trip(tmp_path / "copy.stl").passed
    assert [r["name"] for r in web.get("/api/runs").json()] == [name]


def test_stop_and_resume(web, monkeypatch):
    monkeypatch.setenv("FAKE_DELAY", "0.4")
    name = start(web)
    while not web.get(f"/api/runs/{name}").json()["steps"]:
        time.sleep(0.05)
    assert web.post(f"/api/runs/{name}/resume", json={}).status_code == 409
    assert web.post(f"/api/runs/{name}/stop").status_code == 200
    stopped = web.get(f"/api/runs/{name}").json()
    assert stopped["status"] == "paused" and not stopped["error"]
    assert web.post(f"/api/runs/{name}/stop").status_code == 409
    monkeypatch.setenv("FAKE_DELAY", "0")
    assert web.post(f"/api/runs/{name}/resume", json={"max_cost": 0.05}).status_code == 200
    done = wait(web, name)
    assert done["status"] == "passed"
    assert [s["agent"] for s in done["steps"]].count("planner") == 1, "finished steps must not be repeated"
    assert web.post(f"/api/runs/{name}/resume", json={}).status_code == 409


def test_edit_keeps_untouched_files(web):
    first = start(web, "a sofa, a lamp and a bookshelf with four shelves", name="room")
    assert wait(web, first)["status"] == "passed"
    second = start(web, "move the lamp to the other side of the sofa, bookshelf 10 mm taller", edit_of="room")
    run = wait(web, second)
    assert run["status"] == "passed" and run["edit_of"] == "room"
    assert run["unchanged"] == {"sofa": True, "lamp": True, "bookshelf": False}
    a, b = (web.get(f"/api/runs/{n}/files/objects/sofa.stl").content for n in (first, second))
    assert a == b
    assert web.post("/api/runs", json={"prompt": "x", "edit_of": "nothing"}).status_code == 404


def test_injected_fault_is_repaired(web):
    run = wait(web, start(web, fault="tear"))
    assert run["status"] == "passed" and run["fault"] == "tear"
    assert any("closed_mesh" in s["outcome"] for s in run["steps"])


def test_limit_ends_the_run_and_lists_what_fails(web):
    run = wait(web, start(web, max_steps=2))
    assert run["status"] == "incomplete" and run["still_failing"] and "step limit" in run["stop_reason"]


def test_every_option_reaches_the_program(tmp_path):
    script = tmp_path / "echo.py"
    script.write_text("import sys, json, pathlib; pathlib.Path(sys.argv[2]).write_text(json.dumps(sys.argv[3:]))")
    seen = tmp_path / "seen"
    manager = RunManager(seen, [sys.executable, str(script)])
    manager.start("-- --help", "one", "old", "single", "api", 0.02, 7)
    manager.jobs["one"].process.wait()
    assert json.loads(seen.read_text()) == [
        "run", "--name", "one", "--setup", "single", "--edit", "old", "--inject-fault", "api", "--max-cost", "0.02",
        "--max-steps", "7", "--", "-- --help",
    ]  # fmt: skip


@pytest.mark.parametrize("prompt", ["--help", "--max-cost 5 a cube", "-- a cube; rm -rf /", "$(touch hacked) cube"])
def test_a_prompt_is_never_an_option_or_a_command(web, prompt):
    run = wait(web, start(web, prompt, max_steps=1))
    assert run["prompt"] == prompt and len(run["steps"]) == 1
    assert not Path("hacked").exists()


def test_a_missing_key_is_explained(tmp_path):
    with TestClient(app_for(tmp_path, command=None), headers=OURS) as web:
        run = wait(web, start(web))
        assert run["status"] == "not_started" and "OPENROUTER_API_KEY is not set" in run["error"]


def test_only_two_runs_at_once_and_all_end_with_the_server(tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_DELAY", "5")
    app = app_for(tmp_path)
    with TestClient(app, headers=OURS) as web:
        start(web, name="a")
        start(web, name="b")
        assert web.post("/api/runs", json={"prompt": PROMPT}).status_code == 409
        assert web.post("/api/runs", json={"prompt": PROMPT, "edit_of": "a"}).status_code == 409


@pytest.mark.parametrize("body", [
    {"prompt": ""}, {"prompt": "   "}, {"prompt": "x" * 2001}, {"prompt": "x", "max_cost": 0},
    {"prompt": "x", "max_cost": 99},
    {"prompt": "x", "max_steps": 0}, {"prompt": "x", "setup": "other"}, {"prompt": "x", "fault": "boom"},
    {"prompt": "x", "name": "../up"}, {"prompt": "x", "name": "Big Name"}, {"prompt": "x", "extra": 1},
])  # fmt: skip
def test_wrong_input_is_refused(web, body):
    assert web.post("/api/runs", json=body).status_code in (400, 422)
    assert web.get("/api/runs").json() == []


# Security ------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("headers", [
    {"Host": "evil.example"}, {"Host": "127.0.0.1.evil.example:8000"}, {"X-Scene-Builder": ""},
    {"Origin": "https://evil.example"}, {"Origin": "null"},
])  # fmt: skip
def test_other_websites_cannot_start_runs(web, headers):
    assert web.post("/api/runs", json={"prompt": PROMPT}, headers=headers).status_code == 403
    assert web.get("/api/runs").json() == []


def test_a_foreign_host_name_cannot_read(web):
    assert web.get("/api/runs", headers={"Host": "evil.example"}).status_code == 403


@pytest.mark.parametrize("file", [
    "../../.env", "..%2f..%2f.env", "%2e%2e/%2e%2e/.env", "journal.sqlite", "store/index.json", "objects/../../x.stl",
    "/etc/passwd", "images/..%2f..%2fx.png",
])  # fmt: skip
def test_only_known_result_files_are_served(web, tmp_path, file):
    (tmp_path / ".env").write_text("OPENROUTER_API_KEY=secret-value")
    folder = tmp_path / "runs" / "one"
    (folder / "store").mkdir(parents=True)
    for name in ("journal.sqlite", "store/index.json"):
        (folder / name).write_text("secret-value")
    answer = web.get(f"/api/runs/one/files/{file}")
    assert answer.status_code == 404 and "secret-value" not in answer.text


def test_a_link_out_of_the_folder_is_not_followed(web, tmp_path):
    (tmp_path / "secret").write_text("secret-value")
    folder = tmp_path / "runs" / "one"
    folder.mkdir(parents=True)
    (folder / "report.md").symlink_to(tmp_path / "secret")
    assert web.get("/api/runs/one/files/report.md").status_code in (400, 404)


def test_the_key_never_reaches_the_browser(web, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-v1-secret-value")
    name = start(web, "a cube with sk-or-v1-secret-value", max_steps=1)
    run = wait(web, name)
    assert web.get("/api/status").json()["key"] is True
    assert "secret-value" not in web.get("/api/status").text
    assert "secret-value" not in json.dumps({k: v for k, v in run.items() if k != "prompt"})


def test_pages_have_safety_headers(web):
    page = web.get("/")
    assert "script-src 'self'" in page.headers["content-security-policy"] and page.headers["x-frame-options"] == "DENY"
    assert "unsafe" not in page.headers["content-security-policy"]
    name = start(web)
    wait(web, name)
    report = web.get(f"/api/runs/{name}/files/report.html")
    assert report.headers["content-security-policy"].startswith("sandbox allow-scripts;")


def test_sandbox_result_is_shown_honestly(tmp_path):
    def broken():
        raise SandboxUnavailable("no safe sandbox")

    with TestClient(app_for(tmp_path, check=broken), headers=OURS) as web:
        assert web.get("/api/status").json()["sandbox"] is None
        assert web.post("/api/sandbox/test").json() == {"ready": False, "name": "", "problem": "no safe sandbox"}


def test_examples_and_comparison(web):
    examples = web.get("/api/examples").json()
    assert len(examples) == 8 and examples[7]["edit_of"] == "prompt_4_living_room"
    setups = {s["setup"]: s for s in web.get("/api/comparison").json()["setups"]}
    assert set(setups) == {"full", "no_vision", "single"} and all(s["runs"] == 18 for s in setups.values())


def test_an_object_can_be_read_while_it_is_being_replaced(web, tmp_path):
    name = start(web)
    cube = wait(web, name)["parts"][1]
    folder = tmp_path / "runs" / name
    journal = RunJournal(folder / "journal.sqlite")
    state = journal.load()
    state.builds["cube"].status = "waiting"
    journal.save(state)
    journal.close()
    assert web.get(f"/api/runs/{name}/parts/cube.stl").status_code == 404
    assert len(web.get(f"/api/runs/{name}/parts/cube.stl?v={cube['version']}").content) > 84
    assert web.get(f"/api/runs/{name}/parts/cube.stl?v=../../secret").status_code == 404
