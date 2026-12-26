"""Runs every web test in an empty folder, so the real key in .env can never be found and no real model is called."""

import pytest


@pytest.fixture(autouse=True)
def empty_folder(tmp_path, monkeypatch, no_network):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:9")  # A run started by mistake cannot reach the internet.
