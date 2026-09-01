"""Tests para comandos de autopilot."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from herramientas.cli_app.commands.autopilot_commands import (
    COMMANDS,
    cmd_auto,
    cmd_autopilot,
    cmd_autopilot_continue,
    cmd_autopilot_status,
    cmd_stop,
)


@pytest.mark.asyncio
async def test_cmd_auto(session, view) -> None:
    with patch(
        "herramientas.cli_app.commands.autopilot_commands.use_cases.ejecutar_autopilot",
        new=AsyncMock(),
    ) as mock_auto:
        await cmd_auto(session, [], view)
        mock_auto.assert_awaited_once()


@pytest.mark.asyncio
async def test_cmd_autopilot(session, view) -> None:
    plan = [{"arco": "001_arco", "capitulo": "001_cap", "descripcion": "escribir"}]
    with (
        patch("herramientas.cli_app.commands.autopilot_commands.ApplicationService") as mock_app,
        patch(
            "herramientas.cli_app.commands.autopilot_commands.use_cases.ejecutar_autopilot_plan",
            new=AsyncMock(),
        ),
    ):
        mock_app.return_value.planificar_autopilot = AsyncMock(return_value=plan)
        await cmd_autopilot(session, ["escribir todo"], view)
    assert session.pending_confirmation is not None
    assert session.pending_confirmation.get("tool_name") == "autopilot"


@pytest.mark.asyncio
async def test_cmd_autopilot_status(session, view) -> None:
    await cmd_autopilot_status(session, [], view)
    assert any("Estado autopilot" in p for p in view.printed)


@pytest.mark.asyncio
async def test_cmd_autopilot_continue(session, view) -> None:
    with patch(
        "herramientas.cli_app.commands.autopilot_commands.use_cases.ejecutar_autopilot",
        new=AsyncMock(),
    ) as mock_auto:
        await cmd_autopilot_continue(session, [], view)
        mock_auto.assert_awaited_once()


@pytest.mark.asyncio
async def test_cmd_stop(session, view) -> None:
    session.pending_confirmation = {"tool_name": "x"}
    await cmd_stop(session, [], view)
    assert session.pending_confirmation is None


def test_registro_comandos() -> None:
    nombres = {c.name for c in COMMANDS}
    assert "plan" in nombres
    assert "auto" in nombres
    assert "autopilot" in nombres
    assert "autopilot_stop" in nombres
    assert "autopilot_status" in nombres
    assert "autopilot_continue" in nombres
    assert "stop" in nombres
