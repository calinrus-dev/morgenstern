"""Tests para comandos de sistema."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from herramientas.cli_app.commands.system_commands import COMMANDS, cmd_clear, cmd_help, cmd_info


@pytest.mark.asyncio
async def test_cmd_help(session, view) -> None:
    await cmd_help(session, [], view)
    assert view.printed or view.logs


@pytest.mark.asyncio
async def test_cmd_info(session, view) -> None:
    await cmd_info(session, [], view)
    assert any("MORGENSTERN" in p for p in view.printed)


@pytest.mark.asyncio
async def test_cmd_clear(session, view) -> None:
    await cmd_clear(session, [], view)
    assert view.cleared


def test_registro_comandos() -> None:
    nombres = {c.name for c in COMMANDS}
    assert "help" in nombres
    assert "info" in nombres
    assert "config" in nombres
    assert "exit" in nombres


@pytest.mark.asyncio
async def test_cmd_exit(session, view) -> None:
    from herramientas.cli_app.commands.system_commands import cmd_exit

    with patch("herramientas.cli_app.commands.system_commands.get_app") as mock_get:
        await cmd_exit(session, [], view)
        mock_get.return_value.exit.assert_called_once()
    assert session._running is False
