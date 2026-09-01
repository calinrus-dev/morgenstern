"""Tests para comandos de exportación."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch

import pytest

from herramientas.cli_app.commands.export_commands import (
    COMMANDS,
    cmd_compilar,
    cmd_exportar,
)


@pytest.mark.asyncio
async def test_cmd_compilar(session, view) -> None:
    target = "herramientas.cli_app.commands.export_commands.use_cases.compilar_proyecto"
    with patch(target) as mock_uc:
        await cmd_compilar(session, [], view)
        mock_uc.assert_awaited_once()


@pytest.mark.asyncio
async def test_cmd_exportar_obra(session, view) -> None:
    target = "herramientas.cli_app.commands.export_commands.use_cases.exportar_obra"
    with patch(target) as mock_uc:
        await cmd_exportar(session, ["obra", "md"], view)
        mock_uc.assert_awaited_once()


@pytest.mark.asyncio
async def test_cmd_exportar_capitulo(session, view) -> None:
    session.active_node = SimpleNamespace(
        tipo="capitulo",
        proyecto="demo",
        arco="001_arco",
        capitulo="001_cap",
    )
    target = "herramientas.cli_app.commands.export_commands.use_cases.exportar_capitulo"
    with patch(target) as mock_uc:
        await cmd_exportar(session, ["capitulo", "epub"], view)
        mock_uc.assert_awaited_once()


def test_registro_comandos() -> None:
    nombres = {c.name for c in COMMANDS}
    assert "compilar" in nombres
    assert "audio" in nombres
    assert "video" in nombres
    assert "exportar" in nombres
