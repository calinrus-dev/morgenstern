"""Tests para comandos de capítulos."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from herramientas.cli_app.commands.chapter_commands import (
    COMMANDS,
    cmd_inyectar,
    cmd_redactar,
    cmd_validar,
)


@pytest.fixture
def capitulo_session(session):
    session.active_node = SimpleNamespace(
        tipo="capitulo",
        proyecto="demo",
        arco="001_arco",
        capitulo="001_cap",
        ruta=Path("/tmp"),
    )
    return session


@pytest.mark.asyncio
async def test_cmd_redactar(capitulo_session, view) -> None:
    target = "herramientas.cli_app.commands.chapter_commands.use_cases.redactar_capitulo"
    with patch(target) as mock_uc:
        await cmd_redactar(capitulo_session, [], view)
        mock_uc.assert_awaited_once()


@pytest.mark.asyncio
async def test_cmd_validar(capitulo_session, view) -> None:
    target = "herramientas.cli_app.commands.chapter_commands.use_cases.validar_capitulo"
    with patch(target) as mock_uc:
        await cmd_validar(capitulo_session, [], view)
        mock_uc.assert_awaited_once()


@pytest.mark.asyncio
async def test_cmd_inyectar_requiere_feedback(capitulo_session, view) -> None:
    await cmd_inyectar(capitulo_session, [], view)
    assert any("Uso" in n for n, _ in view.notifications)


def test_registro_comandos() -> None:
    nombres = {c.name for c in COMMANDS}
    assert "redactar" in nombres
    assert "auditar" in nombres
    assert "validar" in nombres
    assert "inyectar" in nombres
    assert "resumen" in nombres
