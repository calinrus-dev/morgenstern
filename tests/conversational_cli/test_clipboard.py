"""Tests del helper de portapapeles."""

from __future__ import annotations

from unittest.mock import patch

from herramientas.conversational_cli.clipboard import copy_to_clipboard


def test_copy_to_clipboard_empty() -> None:
    assert copy_to_clipboard("") is False


def test_copy_to_clipboard_windows() -> None:
    with patch(
        "herramientas.conversational_cli.clipboard.subprocess.run"
    ) as mock_run, patch("sys.platform", "win32"):
        mock_run.return_value = None
        assert copy_to_clipboard("hola") is True
        mock_run.assert_called_once()


def test_copy_to_clipboard_failure() -> None:
    with patch(
        "herramientas.conversational_cli.clipboard.subprocess.run",
        side_effect=FileNotFoundError(),
    ), patch("sys.platform", "linux"):
        assert copy_to_clipboard("hola") is False
