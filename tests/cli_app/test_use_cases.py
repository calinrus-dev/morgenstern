"""Tests de contrato para los casos de uso del CLI."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from herramientas import compilador as compilador_mod
from herramientas import paths as paths_mod
from herramientas.cli_app.use_cases import (
    UseCaseCallbacks,
    compilar_proyecto,
    redactar_capitulo,
)
from herramientas.providers import RespuestaLLM
from herramientas.services import Artifact


@pytest.fixture
def session(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    """Sesión mínima para los casos de uso."""
    monkeypatch.setattr(paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
    monkeypatch.setattr(compilador_mod, "ROOT_DIR", tmp_path)
    slug = "test_uc"
    base = tmp_path / "proyectos" / slug
    cap_dir = base / "arcos" / "001_arco" / "capitulos" / "001_cap"
    cap_dir.mkdir(parents=True)
    (cap_dir / "texto_v1.md").write_text("# Capítulo 1\n\nTexto.", encoding="utf-8")

    llm = AsyncMock()
    llm.generate.return_value = RespuestaLLM(
        texto="Borrador.", tokens_entrada=5, tokens_salida=5, modelo="mock", proveedor="mock"
    )
    llm.proveedor = "mock"
    llm.model = "mock"

    nodo = SimpleNamespace(proyecto=slug, arco="001_arco", capitulo="001_cap")
    return SimpleNamespace(
        active_node=nodo,
        active_project=slug,
        llm_client=llm,
    )


@pytest.fixture
def callbacks() -> UseCaseCallbacks:
    return UseCaseCallbacks(
        log=MagicMock(),
        phase=MagicMock(),
        ok=MagicMock(),
        fail=MagicMock(),
    )


@pytest.fixture
def spinner_factory() -> MagicMock:
    spinner = MagicMock()
    spinner.start = MagicMock()
    spinner.stop = AsyncMock()
    return MagicMock(return_value=spinner)


@pytest.mark.asyncio
async def test_redactar_capitulo(
    session: SimpleNamespace,
    callbacks: UseCaseCallbacks,
    spinner_factory: MagicMock,
) -> None:
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(
            "herramientas.cli_app.use_cases.ApplicationService.generar_borrador",
            AsyncMock(
                return_value=Artifact(
                    task_id="t_123",
                    proyecto=session.active_node.proyecto,
                    slugs=("001_arco", "001_cap"),
                    tipo="redaccion",
                    ruta_staging=Path("x"),
                    ruta_diff=None,
                    ruta_meta=Path("x"),
                )
            ),
        )
        await redactar_capitulo(session, callbacks, spinner_factory)
    callbacks.ok.assert_called_once()
    assert "t_123" in callbacks.ok.call_args[0][0]


@pytest.mark.asyncio
async def test_compilar_proyecto(
    session: SimpleNamespace,
    callbacks: UseCaseCallbacks,
    spinner_factory: MagicMock,
) -> None:
    ruta = await compilar_proyecto(session, callbacks, spinner_factory)
    assert ruta.name.endswith(".epub")
    callbacks.ok.assert_called_once()
