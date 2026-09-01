"""Tests para los módulos de esquema de herramientas."""

from __future__ import annotations

from herramientas.services.tooling.schema import schema_interno
from herramientas.services.tooling.schema_core import herramientas_core
from herramientas.services.tooling.schema_extra import herramientas_extra


def test_schema_core_tiene_herramientas_esperadas() -> None:
    nombres = {h["nombre"] for h in herramientas_core()}
    assert nombres == {
        "read",
        "create_artifact",
        "edit_staging",
        "audit",
        "plan",
        "search_lore",
        "compile_verify",
    }


def test_schema_extra_tiene_herramientas_esperadas() -> None:
    nombres = {h["nombre"] for h in herramientas_extra()}
    assert nombres == {
        "init_project",
        "create_container",
        "update_system_prompt",
        "status",
        "create_arc",
        "create_chapter",
        "create_character",
    }


def test_schema_interno_es_suma_de_core_y_extra() -> None:
    total = schema_interno()
    assert len(total) == len(herramientas_core()) + len(herramientas_extra())
    nombres = {h["nombre"] for h in total}
    assert "read" in nombres
    assert "create_character" in nombres


def test_cada_herramienta_tiene_descripcion_y_parametros() -> None:
    for h in schema_interno():
        assert "nombre" in h
        assert "descripcion" in h
        assert "parametros" in h
        assert "required" in h


def test_read_requiere_ruta() -> None:
    read = next(h for h in schema_interno() if h["nombre"] == "read")
    assert "ruta" in read["required"]
