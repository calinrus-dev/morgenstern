"""Tests para el executor de lectura."""

from __future__ import annotations

from pathlib import Path

import pytest

from herramientas.services.tooling.errors import ToolSecurityError
from herramientas.services.tooling.executor_read import tool_read
from herramientas.services.tooling.security import MAX_READ_BYTES


@pytest.fixture
def proyecto(tmp_path: Path) -> Path:
    return tmp_path


def test_tool_read_existente(proyecto: Path) -> None:
    (proyecto / "notas.md").write_text("# Hola", encoding="utf-8")
    assert tool_read("notas.md", proyecto) == "# Hola"


def test_tool_read_no_existe(proyecto: Path) -> None:
    resultado = tool_read("inexistente.md", proyecto)
    assert "no existe" in resultado


def test_tool_read_denegado_path_traversal(proyecto: Path) -> None:
    with pytest.raises(ToolSecurityError, match="fuera del proyecto"):
        tool_read("../fuera.md", proyecto)


def test_tool_read_trunca_contenido_grande(proyecto: Path) -> None:
    contenido = "x" * (MAX_READ_BYTES + 100)
    (proyecto / "grande.md").write_text(contenido, encoding="utf-8")
    resultado = tool_read("grande.md", proyecto)
    assert "[truncado" in resultado
    assert len(resultado.encode("utf-8")) <= MAX_READ_BYTES + 50
