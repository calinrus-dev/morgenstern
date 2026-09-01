"""Tests del tema visual centralizado."""

from __future__ import annotations

from herramientas.conversational_cli.theme import Theme


def test_default_theme_colors() -> None:
    theme = Theme()
    assert theme.assistant_color == "#0ea5e9"
    assert theme.user_color == "#22c55e"
    assert theme.error_color == "#ef4444"


def test_theme_styles() -> None:
    theme = Theme()
    assert "bold" in theme.user_style()
    assert theme.assistant_style() == "bold #0ea5e9"


def test_theme_custom_palette() -> None:
    theme = Theme(background="#000000", text="#ffffff")
    assert theme.background == "#000000"
    assert theme.text == "#ffffff"
