"""Tests para la fachada legacy de herramientas de la TUI."""

from __future__ import annotations

from herramientas import tui_tools


def test_renderizar_esquema_herramientas():
    esquema = tui_tools.renderizar_esquema_herramientas()
    assert isinstance(esquema, str)
    assert "read" in esquema or "edit" in esquema or esquema == ""


def test_ejecutar_llamada_herramienta_desconocida():
    resultado = tui_tools.ejecutar_llamada_herramienta({"nombre": "no_existe", "argumentos": {}})
    assert "Error" in resultado


def test_ejecutar_llamada_herramienta_resultado_str():
    resultado = tui_tools.ejecutar_llamada_herramienta({
        "nombre": "read",
        "argumentos": {"ruta": "proyectos/demo/config_proyecto.md"},
    })
    assert isinstance(resultado, str)
