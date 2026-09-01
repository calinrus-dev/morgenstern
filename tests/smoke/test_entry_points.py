"""Smoke tests de entry points CLI.

Verifica que los comandos principales carguen y respondan --help sin
excepciones. Estos tests son la red de seguridad del refactor: si un entry
point deja de funcionar, lo detectamos antes de que afecte a producción.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

PYTHON_MODULE_CASES: list[tuple[str, list[str]]] = [
    ("herramientas.cli", ["--help"]),
    ("herramientas.cli", ["doctor", "--help"]),
    ("herramientas.compilador", ["--help"]),
    ("herramientas.validadores", ["--help"]),
    ("herramientas.audio_pipeline", ["--help"]),
    ("herramientas.video_pipeline", ["--help"]),
    ("herramientas.bricks", ["--help"]),
    ("herramientas.conversational_cli.main", ["--help"]),
]


def _python() -> Path:
    return Path(sys.executable)


def _run(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args,
        cwd=Path(__file__).resolve().parents[2],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


@pytest.mark.parametrize(("module", "extra_args"), PYTHON_MODULE_CASES)
@pytest.mark.smoke
def test_python_module_help(module: str, extra_args: list[str]) -> None:
    """Cada módulo ejecutable debe responder --help sin fallar."""
    result = _run([str(_python()), "-m", module, *extra_args])
    assert result.returncode == 0, (
        f"python -m {module} {' '.join(extra_args)} "
        f"falló con rc={result.returncode}\n"
        f"stdout: {result.stdout}\nstderr: {result.stderr}"
    )
    output = (result.stdout + result.stderr).lower()
    assert "usage:" in output, f"{module} no mostró mensaje de ayuda"
    assert "runtimewarning" not in result.stderr.lower()


@pytest.mark.smoke
def test_cli_app_main_imports() -> None:
    """El entry point interactivo debe importarse sin errores."""
    result = _run([
        str(_python()),
        "-c",
        "from herramientas.cli_app.main import main; print('cli_app.main ok')",
    ])
    assert result.returncode == 0, (
        f"Import de cli_app.main falló: {result.stderr}"
    )
    assert "cli_app.main ok" in result.stdout
