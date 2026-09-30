"""Persistencia de preferencias sin modificar las claves existentes."""

import os
from pathlib import Path
from unittest.mock import patch

import pytest
from dotenv import dotenv_values

from herramientas.services.ui_settings import save_settings, settings_environment


def test_save_preserves_secrets_and_comments(tmp_path: Path) -> None:
    path = tmp_path / ".env"
    path.write_text("# local\nEXAMPLE_SECRET='do-not-change'\nLLM_MODEL='old'\n", encoding="utf-8")
    save_settings(path, {"LLM_MODEL": "custom/model", "MORGENSTERN_THEME": "claro"})
    assert dotenv_values(path) == {
        "EXAMPLE_SECRET": "do-not-change",
        "LLM_MODEL": "custom/model",
        "MORGENSTERN_THEME": "claro",
    }
    assert "# local" in path.read_text(encoding="utf-8")
    assert not list(tmp_path.glob(".settings-*"))


def test_save_failure_is_atomic(tmp_path: Path) -> None:
    path = tmp_path / ".env"
    path.write_text("LLM_MODEL=old\n", encoding="utf-8")
    with (
        patch("herramientas.services.ui_settings.set_key", side_effect=OSError("disk full")),
        pytest.raises(OSError, match="disk full"),
    ):
        save_settings(path, {"LLM_MODEL": "new"})
    assert path.read_text(encoding="utf-8") == "LLM_MODEL=old\n"
    assert not list(tmp_path.glob(".settings-*"))


def test_environment_rolls_back(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_MODEL", "old")
    monkeypatch.delenv("MORGENSTERN_THEME", raising=False)
    with (
        pytest.raises(RuntimeError),
        settings_environment({"LLM_MODEL": "new", "MORGENSTERN_THEME": "claro"}),
    ):
        assert os.environ["LLM_MODEL"] == "new"
        raise RuntimeError("invalid client")
    assert os.environ["LLM_MODEL"] == "old"
    assert "MORGENSTERN_THEME" not in os.environ


def test_unknown_settings_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        save_settings(tmp_path / ".env", {"OPENAI_API_KEY": "not-accepted-here"})
    with pytest.raises(ValueError), settings_environment({"PATH": "wrong"}):
        pytest.fail("Must not accept system variables")
