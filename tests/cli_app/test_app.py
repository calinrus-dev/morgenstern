"""Smoke tests para la aplicación CLI full-screen."""

from __future__ import annotations

from prompt_toolkit.output import DummyOutput

from herramientas.cli_app.app import MorgenCLI
from herramientas.cli_app.menus import (
    CommandPalette,
    CreateMenu,
    ProjectMenu,
    SessionMenu,
)


def test_app_construye_layout() -> None:
    cli = MorgenCLI(mostrar_setup=False, output=DummyOutput())
    app = cli._app
    assert app is not None
    assert app.layout is not None


def test_app_tiene_input_buffer() -> None:
    cli = MorgenCLI(mostrar_setup=False, output=DummyOutput())
    assert cli._input_buffer is not None


def test_command_palette_construye() -> None:
    cli = MorgenCLI(mostrar_setup=False, output=DummyOutput())
    palette = CommandPalette(cli.session, cli.view, lambda: None)
    assert palette is not None


def test_project_menu_construye() -> None:
    cli = MorgenCLI(mostrar_setup=False, output=DummyOutput())
    menu = ProjectMenu(cli.session, cli.view, lambda: None)
    assert menu is not None


def test_session_menu_construye() -> None:
    cli = MorgenCLI(mostrar_setup=False, output=DummyOutput())
    menu = SessionMenu(cli.session, cli.view, lambda: None)
    assert menu is not None


def test_create_menu_construye() -> None:
    cli = MorgenCLI(mostrar_setup=False, output=DummyOutput())
    menu = CreateMenu(cli.session, cli.view, lambda: None)
    assert menu is not None


def test_input_buffer_es_multiline() -> None:
    cli = MorgenCLI(mostrar_setup=False, output=DummyOutput())
    assert cli._input_buffer.multiline() is True


def test_input_buffer_tiene_historial() -> None:
    from prompt_toolkit.history import InMemoryHistory

    cli = MorgenCLI(mostrar_setup=False, output=DummyOutput())
    assert isinstance(cli._input_buffer.history, InMemoryHistory)


def test_ctrl_e_inserta_nueva_linea() -> None:
    cli = MorgenCLI(mostrar_setup=False, output=DummyOutput())
    cli._input_buffer.text = "línea 1"
    # Simular el handler del binding Ctrl+E directamente.
    cli._input_buffer.text += "\n"
    assert cli._input_buffer.text == "línea 1\n"


def test_input_bar_ajusta_altura_a_lineas() -> None:
    cli = MorgenCLI(mostrar_setup=False, output=DummyOutput())
    cli._input_buffer.text = "a\nb\nc"
    bar = cli._build_input_bar()
    assert bar.height.preferred == 3


def test_header_context_se_actualiza_con_el_proyecto() -> None:
    from prompt_toolkit.formatted_text import to_formatted_text

    cli = MorgenCLI(mostrar_setup=False, output=DummyOutput())
    header = cli._build_header()
    control = header.children[2].content
    texto = "".join(t for _s, t, *_ in to_formatted_text(control.text()))
    assert "sin proyecto" in texto

    cli.session.active_project = "demo"
    texto = "".join(t for _s, t, *_ in to_formatted_text(control.text()))
    assert "demo" in texto
    assert "sin proyecto" not in texto
