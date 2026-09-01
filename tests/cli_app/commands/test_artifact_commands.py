"""Tests para comandos de artefactos y confirmaciones."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

from herramientas.cli_app.commands.artifact_commands import (
    COMMANDS,
    cmd_aceptar,
    cmd_denegar,
    cmd_modificar,
    cmd_revert,
)
from herramientas.services import FlightMode


@pytest.mark.asyncio
async def test_cmd_aceptar_artefacto(session, view) -> None:
    session.pending_confirmation = {"tool_name": "create_artifact", "task_id": "t_001"}
    session.state_machine.es = lambda m: m == FlightMode.WAITING_HUMAN
    with patch("herramientas.cli_app.commands.artifact_commands.ArtifactService") as mock_svc:
        mock_svc.return_value.aplicar.return_value = Path("texto_v002.md")
        await cmd_aceptar(session, [], view)
    assert session.pending_confirmation is None
    assert any("Aplicado" in msg for msg, _ in view.logs)


@pytest.mark.asyncio
async def test_cmd_denegar_artefacto(session, view) -> None:
    session.pending_confirmation = {"tool_name": "create_artifact", "task_id": "t_001"}
    session.state_machine.es = lambda m: m == FlightMode.WAITING_HUMAN
    with patch("herramientas.cli_app.commands.artifact_commands.ArtifactService") as mock_svc:
        await cmd_denegar(session, [], view)
        mock_svc.return_value.rechazar.assert_called_once_with("t_001")
    assert session.pending_confirmation is None


@pytest.mark.asyncio
async def test_cmd_modificar(session, view) -> None:
    session.pending_confirmation = {"tool_name": "create_artifact", "task_id": "t_001"}
    with patch("herramientas.cli_app.commands.artifact_commands.ArtifactService") as mock_svc:
        await cmd_modificar(session, ["t_001", "más diálogo"], view)
        mock_svc.return_value.modificar.assert_called_once_with("t_001", "más diálogo")


@pytest.mark.asyncio
async def test_cmd_revert(session, view) -> None:
    with patch("herramientas.cli_app.commands.artifact_commands.ArtifactService") as mock_svc:
        mock_svc.return_value.revertir.return_value = Path("texto_v001.md")
        await cmd_revert(session, ["t_001"], view)
        mock_svc.return_value.revertir.assert_called_once_with("t_001")


def test_registro_comandos() -> None:
    nombres = {c.name for c in COMMANDS}
    assert "artefactos" in nombres
    assert "aceptar" in nombres
    assert "denegar" in nombres
    assert "modificar" in nombres
    assert "revert" in nombres
    assert "preview" in nombres
    assert "diffs" in nombres
