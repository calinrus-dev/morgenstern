"""Tests para el módulo de tema visual del CLI."""

from __future__ import annotations

import pytest
from rich.theme import Theme

from herramientas.cli_app.theme import (
    PALETA,
    PROMPT_TOOLKIT_STYLE,
    RICH_THEME,
    theme,
)


def test_theme_devuelve_color() -> None:
    assert theme("bg_base") == PALETA["bg_base"]


def test_theme_color_inexistente() -> None:
    with pytest.raises(KeyError):
        theme("no_existe")


def test_rich_theme_es_instancia_theme() -> None:
    assert isinstance(RICH_THEME, Theme)


def test_prompt_toolkit_style_contiene_claves_esperadas() -> None:
    assert "header" in PROMPT_TOOLKIT_STYLE
    assert "chat-area" in PROMPT_TOOLKIT_STYLE
    assert PROMPT_TOOLKIT_STYLE["frame.border"].startswith("fg:")
