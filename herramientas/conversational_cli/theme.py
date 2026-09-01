"""Tema visual centralizado de la TUI conversacional de MORGENSTERN."""

from __future__ import annotations

import logging
from dataclasses import dataclass, fields
from typing import Any

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Theme:
    """Paleta de colores y estilos de la interfaz."""

    # Roles de mensaje
    user_color: str = "#22c55e"
    assistant_color: str = "#0ea5e9"
    system_color: str = "#94a3b8"
    error_color: str = "#ef4444"
    thinking_color: str = "#f59e0b"

    # Estados
    active_color: str = "#22c55e"
    done_color: str = "#64748b"
    failed_color: str = "#ef4444"
    pending_color: str = "#f59e0b"

    # Etiquetas
    thinking_label: str = "🧠 Thinking"

    # UI
    background: str = "#0b1120"
    surface: str = "#111827"
    border: str = "#1f2b3d"
    primary: str = "#0ea5e9"
    text: str = "#f8fafc"
    muted: str = "#94a3b8"

    def user_style(self) -> str:
        return f"bold {self.user_color}"

    def assistant_style(self) -> str:
        return f"bold {self.assistant_color}"

    def system_style(self) -> str:
        return f"{self.system_color}"

    def error_style(self) -> str:
        return f"bold {self.error_color}"

    def thinking_style(self) -> str:
        return f"{self.thinking_color}"


THEME = Theme()

_TEMAS: dict[str, Theme] = {
    "oscuro": Theme(),
    "claro": Theme(
        background="#f8fafc",
        surface="#e2e8f0",
        border="#cbd5e1",
        text="#0f172a",
        muted="#64748b",
    ),
}

_tema_activo = "oscuro"


def current_theme() -> str:
    """Devuelve el nombre del tema activo."""
    return _tema_activo


def set_theme(name: str) -> None:
    """Aplica el tema ``name`` mutando ``THEME`` in-place.

    Mutar el objeto (en vez de reasignarlo) garantiza que los módulos que
    importaron ``THEME`` directamente (binding congelado) vean el cambio
    sin necesidad de reinstanciar nada.
    """
    global _tema_activo
    paleta = _TEMAS.get(name)
    if paleta is None:
        soportados = ", ".join(sorted(_TEMAS))
        raise ValueError(f"Tema desconocido: {name}. Soportados: {soportados}")
    for campo in fields(THEME):
        object.__setattr__(THEME, campo.name, getattr(paleta, campo.name))
    _tema_activo = name


def apply_to_app(app: Any) -> None:
    """Actualiza el tema de la aplicación Textual en runtime (best-effort).

    Cambia el tema base de Textual (claro/oscuro) y fuerza un refresco del
    layout para que las variables CSS (``$surface``, ``$primary``...) se
    recalculen. Pensado para ser invocado desde ``app.refresh_theme()``.
    """
    try:
        app.theme = "textual-light" if _tema_activo == "claro" else "textual-dark"
    except Exception:
        logger.debug("La app no permite cambiar 'theme' en runtime.", exc_info=True)
    refresh = getattr(app, "refresh", None)
    if callable(refresh):
        try:
            refresh(layout=True)
        except Exception:
            logger.debug("No se pudo refrescar la app tras el cambio de tema.", exc_info=True)
