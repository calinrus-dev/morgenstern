"""Smoke tests para la aplicación TUI conversacional."""

from __future__ import annotations

import pytest

from herramientas import bricks
from herramientas.conversational_cli.app import MorgenTextualApp


@pytest.mark.asyncio
async def test_app_mounts_widgets() -> None:
    app = MorgenTextualApp()
    async with app.run_test() as pilot:
        assert app.chat is not None
        assert app.input_box is not None
        assert app.status is not None
        assert app.search_bar is not None
        assert app.project_picker is not None
        assert app.model_picker is not None
        assert app.chat_picker is not None
        assert app.todo_panel is not None
        await pilot.pause()


@pytest.mark.asyncio
async def test_action_new_project_prompt() -> None:
    app = MorgenTextualApp()
    async with app.run_test() as pilot:
        app.action_new_project_prompt()
        await pilot.pause()
        assert app.input_box.text == "/create project "


@pytest.mark.asyncio
async def test_action_show_search() -> None:
    app = MorgenTextualApp()
    async with app.run_test() as pilot:
        app.action_show_search()
        await pilot.pause()
        assert app.search_bar.styles.display == "block"


@pytest.mark.asyncio
async def test_action_hide_search() -> None:
    app = MorgenTextualApp()
    async with app.run_test() as pilot:
        app.action_show_search()
        app.search_input.value = "hola"
        app.action_hide_search()
        await pilot.pause()
        assert app.search_bar.styles.display == "none"
        assert app.search_input.value == ""


@pytest.mark.asyncio
async def test_navigation_commands_open_pickers_without_busy() -> None:
    """/project, /node, /chat, /model sin args abren el picker y no bloquean input."""
    app = MorgenTextualApp()
    async with app.run_test() as pilot:
        for command, picker_attr in [
            ("/project", "project_picker"),
            ("/chat", "chat_picker"),
            ("/model", "model_picker"),
        ]:
            app.input_box.focus()
            app.input_box.text = command
            await pilot.press("enter")
            await pilot.pause()
            picker = getattr(app, picker_attr)
            assert picker.styles.display == "block", f"{command} should open {picker_attr}"
            assert not app.busy
            assert not app.input_box.disabled
            picker.action_close()
            await pilot.pause()


@pytest.mark.asyncio
async def test_project_picker_has_create_button() -> None:
    app = MorgenTextualApp()
    async with app.run_test() as pilot:
        app.action_show_project_picker()
        await pilot.pause()
        create_btn = app.project_picker.query_one("#picker-create")
        assert create_btn is not None


@pytest.mark.asyncio
async def test_navigation_commands_with_args_still_execute() -> None:
    """/project <slug> sigue cambiando de proyecto sin abrir picker."""
    bricks.init_proyecto("demo")
    app = MorgenTextualApp()
    async with app.run_test() as pilot:
        app.input_box.text = "/project demo"
        await pilot.press("enter")
        await pilot.pause()
        assert app.project_picker.styles.display == "none"
        assert app.session.project == "demo"
