"""Tests para CLIView."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

from herramientas.cli_app.statusline import _git_status, _safe_cwd
from herramientas.cli_app.view import CLIView


def test_view_log_registra_mensaje() -> None:
    view = CLIView()
    view.log("hola", style="green")
    # No hay assert directo; validamos que no lance.


def test_view_print_text_no_escapa() -> None:
    view = CLIView()
    view.print_text("texto plano")


def test_view_print_markdown() -> None:
    view = CLIView()
    view.print_markdown("# título")


def test_view_get_text_es_iterable() -> None:
    from prompt_toolkit.formatted_text import FormattedText

    view = CLIView()
    view.log("hola")
    texto = view._get_text()
    assert isinstance(texto, FormattedText)


def test_safe_cwd_trunca_largo(monkeypatch: Any) -> None:
    class FakePath:
        def relative_to(self, _other: Any) -> Any:
            raise ValueError

        def __str__(self) -> str:
            return "C:" + "\\a" * 50

    monkeypatch.setattr("herramientas.cli_app.statusline.Path.cwd", lambda: FakePath())
    monkeypatch.setattr(
        "herramientas.cli_app.statusline.Path.home", lambda: Path("C:\\Users\\calin")
    )
    resultado = _safe_cwd()
    assert resultado.startswith("...")
    assert len(resultado) <= 53


def test_git_status_sin_repo() -> None:
    with patch("subprocess.run") as mock_run:
        mock_run.return_value = SimpleNamespace(returncode=128, stdout="", stderr="")
        branch, added, deleted = _git_status()
        assert branch is None
        assert added == 0
        assert deleted == 0


def test_git_status_parsea_branch_y_stats() -> None:
    stdout_lines = [
        "## master...origin/master",
        " M file1.md",
        "A  file2.md",
        " D file3.md",
        "?? file4.md",
        "",
    ]
    with patch("subprocess.run") as mock_run:
        mock_run.return_value = SimpleNamespace(
            returncode=0,
            stdout="\n".join(stdout_lines),
            stderr="",
        )
        branch, added, deleted = _git_status()
        assert branch == "master"
        assert added == 3
        assert deleted == 1


def test_terminal_width_usa_tamano_real(monkeypatch: Any) -> None:
    import os
    import shutil

    from herramientas.cli_app.view import _terminal_width

    monkeypatch.setattr(
        shutil, "get_terminal_size", lambda _fb: os.terminal_size((80, 24))
    )
    assert _terminal_width() == 80


def test_rich_to_ansi_respeta_ancho_terminal(monkeypatch: Any) -> None:
    import re

    from rich.text import Text

    from herramientas.cli_app.view import _rich_to_ansi

    # Con TERM=dumb rich ignora el ancho explícito y asume 80 columnas.
    monkeypatch.setenv("TERM", "xterm")
    monkeypatch.setattr("herramientas.cli_app.view._terminal_width", lambda: 60)
    ansi = _rich_to_ansi(Text("palabra " * 40))
    lineas = re.sub(r"\x1b\[[0-9;]*m", "", ansi).splitlines()
    assert all(len(linea) <= 60 for linea in lineas)
