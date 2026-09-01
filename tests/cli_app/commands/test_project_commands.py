"""Tests para comandos de proyectos y navegación."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

from herramientas.cli_app.commands.project_commands import (
    COMMANDS,
    cmd_cd,
    cmd_find,
    cmd_init,
)


@pytest.mark.asyncio
async def test_cmd_init(session, view) -> None:
    with patch(
        "herramientas.cli_app.commands.project_commands.ApplicationService.crear_proyecto",
        return_value=Path("proyectos/demo"),
    ):
        await cmd_init(session, ["demo"], view)
    assert any("Proyecto creado" in n for n, _ in view.notifications)


@pytest.mark.asyncio
async def test_cmd_cd(session, view) -> None:
    await cmd_cd(session, ["demo", "001_arco", "001_cap"], view)
    assert session.active_node is not None
    assert session.active_node.tipo == "capitulo"
    assert session.active_node.arco == "001_arco"
    assert session.active_node.capitulo == "001_cap"


@pytest.mark.asyncio
async def test_cmd_find(session, view, tmp_path: Path) -> None:
    proyecto = tmp_path / "demo_find"
    proyecto.mkdir()
    with patch(
        "herramientas.cli_app.commands.project_commands.ApplicationService.listar_proyectos",
        return_value=[proyecto],
    ):
        await cmd_find(session, ["demo_find"], view)
    assert session.active_project == "demo_find"


def test_registro_comandos() -> None:
    nombres = {c.name for c in COMMANDS}
    assert "init" in nombres
    assert "arco" in nombres
    assert "capitulo" in nombres
    assert "personaje" in nombres
    assert "cd" in nombres
    assert "find" in nombres
