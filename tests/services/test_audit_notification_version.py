"""Tests de auditoría: versión dinámica en NotificationService."""

from __future__ import annotations

from herramientas import __version__
from herramientas.services import DiscordBackend, NotificationService


def test_version_lee_init() -> None:
    assert __version__ == NotificationService.VERSION
    assert NotificationService.VERSION != "13.0.0"  # antes hardcodeada


def test_render_usa_version_dinamica() -> None:
    payload = {
        "evento": "AUTO_HALTED",
        "proyecto": "p",
        "razon": "fallo",
        "timestamp": "2026-01-01T00:00:00Z",
    }
    mensaje = DiscordBackend._render(payload)
    assert f"MORGENSTERN v{__version__}" in mensaje
