"""Utilidades compartidas para comandos del CLI de MORGENSTERN."""

from __future__ import annotations

from pathlib import Path

from herramientas import paths as paths_mod
from herramientas.cli_app.session import MorgenSession


def _ruta_system_prompt(proyecto: str | None = None) -> Path:
    if proyecto:
        return (
            paths_mod.ROOT_DIR
            / "proyectos"
            / proyecto
            / ".agentes"
            / "prompts"
            / "agente_tui_v2.md"
        )
    return paths_mod.ROOT_DIR / "herramientas" / "prompts" / "agente_tui_v2.md"


def _cargar_system_prompt(session: MorgenSession) -> str:
    if session.active_project:
        ruta_proyecto = _ruta_system_prompt(session.active_project)
        if ruta_proyecto.exists():
            return ruta_proyecto.read_text(encoding="utf-8")
        ruta_legacy = ruta_proyecto.with_name("agente_tui.md")
        if ruta_legacy.exists():
            return ruta_legacy.read_text(encoding="utf-8")
    ruta_global = _ruta_system_prompt()
    if ruta_global.exists():
        return ruta_global.read_text(encoding="utf-8")
    ruta_legacy_global = ruta_global.with_name("agente_tui.md")
    if ruta_legacy_global.exists():
        return ruta_legacy_global.read_text(encoding="utf-8")
    return (
        "Eres un asistente experto en la factoría MORGENSTERN. "
        "Responde en español, de forma concisa y útil."
    )
