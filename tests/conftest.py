"""Aislamiento obligatorio del runner, también en cada proceso de pytest-xdist."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

import pytest

SOURCE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOURCE_ROOT))


@pytest.hookimpl(tryfirst=True)
def pytest_configure(config: pytest.Config) -> None:
    """Aísla los defaults de importación antes de coleccionar módulos de producción."""
    sandbox = tempfile.TemporaryDirectory(prefix="morgenstern-pytest-")
    sandbox_path = Path(sandbox.name).resolve()

    def cleanup() -> None:
        # Solo se elimina el directorio recién creado por este proceso, nunca proyectos/.
        if sandbox_path.parent != Path(tempfile.gettempdir()).resolve():
            raise RuntimeError("El sandbox de pruebas salió de la carpeta temporal.")
        sandbox.cleanup()

    config.add_cleanup(cleanup)
    environment = pytest.MonkeyPatch()
    config.add_cleanup(environment.undo)
    environment.setenv("MORGENSTERN_ROOT", str(sandbox_path))
    environment.setenv("MORGENSTERN_LOG_DIR", str(sandbox_path / "logs"))
    environment.setenv("MORGENSTERN_CACHE_DIR", str(sandbox_path / "cache"))
    environment.setenv("DEFAULT_DIST_DIR", str(sandbox_path / "distribucion"))
    environment.setenv("MORGENSTERN_TELEMETRY_FILE", str(sandbox_path / "logs" / "telemetry.jsonl"))
    environment.setenv("PYTHON_DOTENV_DISABLED", "1")
    # También compatible con versiones de python-dotenv anteriores a la variable anterior.
    import dotenv

    environment.setattr(dotenv, "load_dotenv", lambda *args, **kwargs: False)
    if os.getenv("RUN_INTEGRATION_TESTS") != "1":
        for key in (
            "KIMI_API_KEY",
            "OPENAI_API_KEY",
            "ANTHROPIC_API_KEY",
            "GEMINI_API_KEY",
            "GOOGLE_API_KEY",
            "OPENROUTER_API_KEY",
            "DEEPSEEK_API_KEY",
            "GROK_API_KEY",
            "XAI_API_KEY",
        ):
            environment.delenv(key, raising=False)
        environment.setenv("LLM_PROVIDER", "mock")
        environment.setenv("LLM_MODEL", "mock")
        environment.setenv("LLM_LOCAL_FALLBACK_ENABLED", "false")
        environment.setenv("LLM_FALLBACK_PROVIDER", "")
        environment.setenv("LLM_DAILY_BUDGET_LIMIT", "")


@pytest.fixture(autouse=True)
def isolated_workspace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Cada test tiene cwd, proyectos, logs y caché propios; ningún cwd relativo es real."""
    monkeypatch.chdir(tmp_path)
    roots = {
        "ROOT_DIR": tmp_path,
        "PROYECTOS_DIR": tmp_path / "proyectos",
        "LOG_DIR": tmp_path / "logs",
        "CACHE_DIR": tmp_path / "cache",
        "DEFAULT_DIST_DIR": tmp_path / "distribucion",
    }
    # Los imports `from ... import ROOT_DIR` mantienen su propia referencia. Se redirigen
    # todos ellos, no solo paths.py: esa era la fuga de los fixtures antiguos.
    for name, module in tuple(sys.modules.items()):
        if name == "herramientas" or name.startswith("herramientas."):
            for attribute, path in roots.items():
                if isinstance(getattr(module, attribute, None), Path):
                    monkeypatch.setattr(module, attribute, path)
    for key, path in (
        ("MORGENSTERN_ROOT", tmp_path),
        ("MORGENSTERN_LOG_DIR", roots["LOG_DIR"]),
        ("MORGENSTERN_CACHE_DIR", roots["CACHE_DIR"]),
        ("DEFAULT_DIST_DIR", roots["DEFAULT_DIST_DIR"]),
        ("MORGENSTERN_TELEMETRY_FILE", roots["LOG_DIR"] / "telemetry.jsonl"),
    ):
        monkeypatch.setenv(key, str(path))
