"""Wrong keys, unusual .env files, impossible limits and broken answers from the model service."""

import os

import httpx
import pytest

from scene_builder.main import main
from scene_builder.model_client.client_interface import FatalModelError, ModelError
from scene_builder.model_client.openrouter import require_key
from scene_builder.settings import load_env_file
from unit.test_model_client import ASK, KEY, client, good


@pytest.mark.parametrize("raw", [
    f"OPENROUTER_API_KEY={KEY}\n".encode(), f"\ufeffOPENROUTER_API_KEY={KEY}\r\n".encode(),
    f"OPENROUTER_API_KEY={KEY}\r\n".encode("utf-16"), f"export OPENROUTER_API_KEY='{KEY}'".encode(),
    f'# my key\nOPENROUTER_API_KEY = "{KEY}"  # from the email\n'.encode(),
])  # fmt: skip
def test_every_usual_way_to_write_the_key_works(tmp_path, monkeypatch, raw):
    monkeypatch.setenv("OPENROUTER_API_KEY", "x")  # So that monkeypatch restores the variable afterwards.
    del os.environ["OPENROUTER_API_KEY"]
    (tmp_path / ".env").write_bytes(raw)
    load_env_file(tmp_path / ".env")
    assert require_key() == KEY


def test_an_unreadable_env_file_is_explained(tmp_path):
    (tmp_path / ".env").write_bytes(b"OPENROUTER_API_KEY=\xe9\xff")
    with pytest.raises(ValueError, match="plain text"):
        load_env_file(tmp_path / ".env")


@pytest.mark.parametrize("key", ["sk-or-v1-abc\ndef", "sk-or-v1-\u0d9a", "my key"])
def test_a_damaged_key_is_refused_at_once(monkeypatch, key):
    monkeypatch.setenv("OPENROUTER_API_KEY", key)
    with pytest.raises(FatalModelError, match="unusual characters"):
        require_key()


@pytest.mark.parametrize("body", [{"choices": []}, {"choices": [{"message": None}]}, {"choices": None}, [], {}])
def test_an_answer_without_text_is_retried(monkeypatch, body):
    c, seen, _, _ = client(monkeypatch, [httpx.Response(200, json=body), good()])
    assert c.ask(ASK).text == "hello" and len(seen) == 2


@pytest.mark.parametrize("problem, says", [
    (httpx.ConnectError("x"), "Check your internet connection"), (httpx.ReadTimeout("x"), "no answer in time"),
    (httpx.Response(404, json={"error": {"message": "No endpoints"}}), "No provider offers"),
])  # fmt: skip
def test_failures_are_explained(monkeypatch, problem, says):
    c, *_ = client(monkeypatch, [problem])
    with pytest.raises(ModelError, match=says):
        c.ask(ASK)


@pytest.mark.parametrize("option", [("--max-cost", "0"), ("--max-cost", "-1"), ("--max-cost", "nan"),
                                    ("--max-cost", "inf"), ("--max-steps", "0"), ("--max-steps", "2.5")])  # fmt: skip
def test_impossible_limits_are_refused(option, capsys):
    with pytest.raises(SystemExit) as stop:
        main(["run", "a cat", *option])
    assert stop.value.code == 2 and "number above 0" in capsys.readouterr().err
