"""Tests para comandos de contexto y lore."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from herramientas.cli_app.commands.lore_commands import COMMANDS, cmd_contexto, cmd_lore


@pytest.mark.asyncio
async def test_cmd_contexto(session, view) -> None:
    await cmd_contexto(session, [], view)
    assert any("System prompt" in p for p in view.printed)


@pytest.mark.asyncio
async def test_cmd_lore(session, view) -> None:
    resultado = SimpleNamespace(titulo="Lore", ruta="lore.md", fragmento="fragmento de lore")
    with patch("herramientas.cli_app.commands.lore_commands.ContextRetriever") as mock_cls:
        mock_cls.return_value.recuperar = AsyncMock(return_value=[resultado])
        await cmd_lore(session, ["magia"], view)
    assert any("Lore relevante" in p for p in view.printed)


def test_registro_comandos() -> None:
    nombres = {c.name for c in COMMANDS}
    assert "contexto" in nombres
    assert "lore" in nombres
