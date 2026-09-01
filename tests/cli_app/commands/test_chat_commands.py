"""Tests para comandos de chat y sesiones."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest

from herramientas.cli_app.commands.chat_commands import (
    COMMANDS,
    cmd_adjuntar,
    cmd_chat,
    cmd_guardar,
    cmd_limpiar_chat,
    cmd_stream,
)


@pytest.mark.asyncio
async def test_cmd_chat_libre(session, view) -> None:
    target = "herramientas.cli_app.commands.chat_commands.enviar_chat_stream"
    with patch(target, new=AsyncMock()) as mock_stream:
        await cmd_chat(session, ["hola", "mundo"], view)
        mock_stream.assert_awaited_once()


@pytest.mark.asyncio
async def test_cmd_stream(session, view) -> None:
    target = "herramientas.cli_app.commands.chat_commands.enviar_chat_stream"
    with patch(target, new=AsyncMock()) as mock_stream:
        await cmd_stream(session, ["hola"], view)
        mock_stream.assert_awaited_once()


@pytest.mark.asyncio
async def test_cmd_guardar(session, view) -> None:
    await cmd_guardar(session, [], view)
    assert session._save_called


@pytest.mark.asyncio
async def test_cmd_limpiar_chat(session, view) -> None:
    session.chat_history.append({"rol": "user", "mensaje": "hola"})
    await cmd_limpiar_chat(session, [], view)
    assert session.chat_history == []


@pytest.mark.asyncio
async def test_cmd_adjuntar(session, view, tmp_path: Path) -> None:
    archivo = tmp_path / "nota.md"
    archivo.write_text("contenido adjunto", encoding="utf-8")
    with patch(
        "herramientas.cli_app.commands.chat_commands._prompt_async",
        new=AsyncMock(return_value=str(archivo)),
    ):
        await cmd_adjuntar(session, [], view)
    assert session.archivo_adjunto is not None
    assert session.archivo_adjunto[0] == str(archivo)


def test_registro_comandos() -> None:
    nombres = {c.name for c in COMMANDS}
    assert "chat" in nombres
    assert "stream" in nombres
    assert "sesiones" in nombres
    assert "adjuntar" in nombres
    assert "guardar" in nombres
    assert "compactar" in nombres
    assert "limpiar_chat" in nombres
    assert "historial" in nombres
