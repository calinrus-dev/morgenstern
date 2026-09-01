"""Tests para comandos de estado y modelo."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from herramientas.cli_app.commands.status_commands import COMMANDS, cmd_modelo, cmd_status


@pytest.mark.asyncio
async def test_cmd_status(session, view) -> None:
    estado = {
        "proyecto": "demo",
        "capitulos_con_texto": 1,
        "capitulos_total": 2,
        "progreso_porcentaje": 50.0,
        "palabras_totales": 100,
        "artefactos_en_staging": 0,
        "tareas_pendientes_aprobadas": 0,
        "detalle_arcos": [
            {"nombre": "001_arco", "con_texto": 1, "total": 2, "progreso": 50.0, "palabras": 100}
        ],
    }
    with patch("herramientas.cli_app.commands.status_commands.DashboardService") as mock_dash:
        mock_dash.return_value.estado_proyecto.return_value = estado
        await cmd_status(session, [], view)
    assert any("Estado del proyecto" in p for p in view.printed)


@pytest.mark.asyncio
async def test_cmd_modelo_muestra_actual(session, view) -> None:
    await cmd_modelo(session, [], view)
    assert any("mock" in msg for msg, _ in view.logs)


@pytest.mark.asyncio
async def test_cmd_modelo_cambia_config(session, view) -> None:
    with patch.object(session, "change_llm") as mock_change:
        await cmd_modelo(session, ["kimi", "kimi-k2.5"], view)
    mock_change.assert_called_once_with("kimi", "kimi-k2.5")


def test_registro_comandos() -> None:
    nombres = {c.name for c in COMMANDS}
    assert "status" in nombres
    assert "costes" in nombres
    assert "modelo" in nombres
    assert "dashboard" in nombres
