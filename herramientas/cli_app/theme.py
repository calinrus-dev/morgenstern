"""Paleta de colores y tema visual de MORGENSTERN TUI.

Centraliza todos los colores de la interfaz y permite alternar entre tema
oscuro (por defecto) y claro en caliente.
"""

from __future__ import annotations

from rich.theme import Theme

PALETA_OSCURA = {
    # Fondos (jerarquía de profundidad)
    "bg_base": "#1a1b26",
    "bg_panel": "#16161e",
    "bg_input": "#1f2335",
    "bg_header": "#16161e",
    "bg_statusline": "#16161e",
    "bg_selected": "#283457",
    "bg_hover": "#24283b",
    # Texto
    "fg_primary": "#c0caf5",
    "fg_secondary": "#565f89",
    "fg_dim": "#414868",
    "fg_bright": "#a9b1d6",
    # Acentos semánticos
    "accent_cyan": "#7dcfff",
    "accent_blue": "#7aa2f7",
    "accent_purple": "#bb9af7",
    "accent_amber": "#e0af68",
    "accent_green": "#9ece6a",
    "accent_red": "#f7768e",
    "accent_orange": "#ff9e64",
}

PALETA_CLARA = {
    # Fondos
    "bg_base": "#f4f6f8",
    "bg_panel": "#e8ecf1",
    "bg_input": "#ffffff",
    "bg_header": "#e8ecf1",
    "bg_statusline": "#e8ecf1",
    "bg_selected": "#d0e3f7",
    "bg_hover": "#dbe4ed",
    # Texto
    "fg_primary": "#1f2937",
    "fg_secondary": "#4b5563",
    "fg_dim": "#9ca3af",
    "fg_bright": "#374151",
    # Acentos semánticos
    "accent_cyan": "#0e7490",
    "accent_blue": "#2563eb",
    "accent_purple": "#7c3aed",
    "accent_amber": "#b45309",
    "accent_green": "#15803d",
    "accent_red": "#dc2626",
    "accent_orange": "#ea580c",
}

PALETA: dict[str, str] = PALETA_OSCURA.copy()
_modo_claro = False


def tema_claro_activo() -> bool:
    """Devuelve True si el tema claro está activo."""
    return _modo_claro


def set_tema_claro() -> None:
    """Activa el tema claro."""
    global _modo_claro
    _modo_claro = True
    PALETA.clear()
    PALETA.update(PALETA_CLARA)


def set_tema_oscuro() -> None:
    """Activa el tema oscuro."""
    global _modo_claro
    _modo_claro = False
    PALETA.clear()
    PALETA.update(PALETA_OSCURA)


def toggle_tema() -> bool:
    """Alterna entre tema claro y oscuro. Devuelve el nuevo estado."""
    global _modo_claro
    _modo_claro = not _modo_claro
    PALETA.clear()
    PALETA.update(PALETA_CLARA if _modo_claro else PALETA_OSCURA)
    return _modo_claro


def theme(color_key: str) -> str:
    """Devuelve el valor HEX de un color de la paleta activa."""
    return PALETA[color_key]


def get_rich_theme() -> Theme:
    """Devuelve el tema Rich según la paleta activa."""
    return Theme(
        {
            "info": theme("accent_blue"),
            "warning": theme("accent_amber"),
            "error": theme("accent_red"),
            "success": theme("accent_green"),
            "bold": f"bold {theme('fg_primary')}",
            "dim": theme("fg_secondary"),
            "markdown.block_quote": theme("fg_secondary"),
            "markdown.code": f"{theme('accent_cyan')} on {theme('bg_panel')}",
            "markdown.h1": f"bold {theme('accent_blue')}",
            "markdown.h2": f"bold {theme('accent_purple')}",
            "markdown.link": f"{theme('accent_blue')} underline",
            "markdown.list": theme("fg_primary"),
        }
    )


def get_prompt_toolkit_style() -> dict[str, str]:
    """Devuelve el estilo de prompt_toolkit según la paleta activa."""
    return {
        "header": f"bg:{theme('bg_header')} fg:{theme('fg_primary')} bold",
        "header-context": f"bg:{theme('bg_header')} fg:{theme('fg_secondary')}",
        "frame": f"bg:{theme('bg_panel')}",
        "frame.border": f"fg:{theme('fg_dim')}",
        "frame.label": f"fg:{theme('accent_blue')} bold",
        "sidebar": f"bg:{theme('bg_panel')} fg:{theme('fg_primary')}",
        "sidebar-title": f"fg:{theme('accent_blue')} bold",
        "chat-frame": f"bg:{theme('bg_base')}",
        "chat-area": f"bg:{theme('bg_base')} fg:{theme('fg_primary')}",
        "input-bar": f"bg:{theme('bg_input')} fg:{theme('fg_primary')}",
        "prompt": f"bold {theme('accent_cyan')}",
        "statusline": f"bg:{theme('bg_statusline')} fg:{theme('fg_secondary')}",
        "separator": f"fg:{theme('fg_dim')}",
        "modal": f"bg:{theme('bg_panel')} fg:{theme('fg_primary')}",
        "modal-title": f"fg:{theme('fg_primary')} bold",
        "modal-selected": f"bg:{theme('bg_selected')} fg:{theme('fg_primary')} bold",
        "completion-menu": f"bg:{theme('bg_panel')} fg:{theme('fg_primary')}",
        "completion-menu.completion": f"bg:{theme('bg_panel')} fg:{theme('fg_primary')}",
        "completion-menu.completion.current": (
            f"bg:{theme('bg_selected')} fg:{theme('fg_primary')} bold"
        ),
        "completion-menu.meta": f"bg:{theme('bg_panel')} fg:{theme('fg_secondary')}",
        "completion-menu.meta.current": f"bg:{theme('bg_selected')} fg:{theme('fg_secondary')}",
        "scrollbar": f"fg:{theme('fg_dim')} bg:{theme('bg_base')}",
    }


# Backwards compatibility: mantiene nombres antiguos como referencias dinámicas.
RICH_THEME = get_rich_theme()
PROMPT_TOOLKIT_STYLE = get_prompt_toolkit_style()
