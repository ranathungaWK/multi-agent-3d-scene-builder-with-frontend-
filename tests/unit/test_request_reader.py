"""Questions, random letters, other languages and spelling mistakes, before any work starts."""

import json

import pytest

import shapes as s
from fakes import FakeTeam
from full_runs.test_full_runs import CUBE_PROMPT, cube_team, go
from scene_builder.agents.request_reader import read_request, same_numbers
from scene_builder.main import start_state
from scene_builder.settings import Settings


def reading(kind="scene", message="", english=""):
    return json.dumps({"kind": kind, "message": message, "english": english})


@pytest.mark.parametrize("kind", ["question", "unclear"])
@pytest.mark.parametrize("setup", ["full", "no_vision", "single"])
def test_no_scene_means_an_answer_and_no_work(tmp_path, kind, setup):
    team = FakeTeam(request_reader=reading(kind, "I only build 3D scenes. Try: a red mug."))
    summary, state, folder = go(tmp_path, "What is the capital of France?", team, setup=setup)
    assert summary["answer"] == "I only build 3D scenes. Try: a red mug."
    assert [r.agent for r in team.requests] == ["request_reader"] and state.finished
    assert not (folder / "scene.stl").exists()


def test_a_missing_message_still_helps_the_user():
    assert "describe an object" in read_request(FakeTeam(request_reader=reading("question")), "m", "hello").message


def test_an_unreadable_reply_never_blocks_a_real_scene():
    assert read_request(FakeTeam(request_reader="no json"), "m", "a cat").kind == "scene"


def test_corrected_text_is_used_by_every_agent_and_the_original_is_kept(tmp_path):
    team = cube_team(request_reader=reading(english=CUBE_PROMPT))
    summary, state, _ = go(tmp_path, "A 20 mm cueb wiht a 10 mm rond hole, on a 40 x 40 mm bsae", team)
    assert summary["all_checks_passed"], summary["still_failing"]
    assert state.prompt.startswith("A 20 mm cueb") and state.request == CUBE_PROMPT
    planner = next(r for r in team.requests if r.agent == "planner")
    assert "cube with a 10 mm round hole" in planner.text and "cueb" not in planner.text


def test_a_translation_may_not_change_numbers():
    assert same_numbers("20 mm, 1,5 cm", "1.5 cm and 20 mm") and not same_numbers("20 mm", "30 mm")
    changed = FakeTeam(request_reader=reading(english="A 30 mm cube"))
    assert read_request(changed, "m", "A 20 mm cueb").english == ""


def test_an_edit_shows_the_reader_the_existing_scene(tmp_path):
    go(tmp_path, CUBE_PROMPT, cube_team(), name="old")
    team = FakeTeam(request_reader=reading("question", "Describe a change."))
    summary, _, _ = go(tmp_path, "how are you?", team, name="new", edit_of="old")
    assert summary["answer"] == "Describe a change." and "20 mm cube" in team.requests[0].text


def test_prompt_too_long_and_unknown_edit_are_refused_without_leftovers(tmp_path):
    settings = Settings(runs_dir=tmp_path)
    with pytest.raises(ValueError, match="4001 characters"):
        start_state(settings, "x" * 4001, "full", None, None)
    with pytest.raises(ValueError, match="no run named"):
        start_state(settings, "make it red", "full", None, "nothing")
    assert not list(tmp_path.iterdir())


def test_neighbours_are_named_so_that_nobody_builds_them_twice():
    from scene_builder.agents.cad_modeller import only_this

    assert only_this(s.item("ball", 20, 20, 20), ["cube", "chair_1", "chair_2"]).endswith(
        "Build ONLY the ball. Others build these: chair, cube."
    )
    assert only_this(s.item("ball", 20, 20, 20), []) == ""


def test_an_edit_that_changes_nothing_is_not_a_success(tmp_path):
    go(tmp_path, CUBE_PROMPT, cube_team(), name="old")
    summary, _, folder = go(
        tmp_path, "make the unicorn bigger", cube_team(planner_edit="{}"), name="new", edit_of="old"
    )
    assert "It contains: cube" in summary["answer"] and not (folder / "scene.stl").exists()
