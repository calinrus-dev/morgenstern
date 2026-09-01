"""Tests para comandos de pricing, proveedores, telemetry y tema."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from herramientas.cli_app.commands.meta_commands import (
    COMMANDS,
    cmd_palancas,
    cmd_pricing,
    cmd_proveedores,
    cmd_telemetry,
    cmd_tema,
)


@pytest.mark.asyncio
async def test_cmd_pricing(session, view) -> None:
    await cmd_pricing(session, [], view)
    assert any("Pricing" in p for p in view.printed)


@pytest.mark.asyncio
async def test_cmd_proveedores(session, view) -> None:
    await cmd_proveedores(session, [], view)
    assert any("Proveedores" in p for p in view.printed)


@pytest.mark.asyncio
async def test_cmd_telemetry(session, view) -> None:
    with patch("herramientas.cli_app.commands.meta_commands.get_collector") as mock_get:
        mock_get.return_value.summary.return_value = {"llm_calls": 1}
        await cmd_telemetry(session, [], view)
    assert any("Métricas" in p for p in view.printed)


@pytest.mark.asyncio
async def test_cmd_tema(session, view) -> None:
    await cmd_tema(session, [], view)
    assert view.notifications


@pytest.mark.asyncio
async def test_cmd_palancas(session, view) -> None:
    await cmd_palancas(session, [], view)
    assert any("Jaula Semántica" in p for p in view.printed)


def test_registro_comandos() -> None:
    nombres = {c.name for c in COMMANDS}
    assert "pricing" in nombres
    assert "proveedores" in nombres
    assert "telemetry" in nombres
    assert "tema" in nombres
    assert "palancas" in nombres
