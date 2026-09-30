"""Recorridos del workbench con Textual Pilot, Bricks real y sin APIs externas."""

from __future__ import annotations

import asyncio
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from textual.events import Paste
from textual.widgets import Button, Input, Select, Static, Tree

from herramientas import bricks, config, paths
from herramientas.conversational_cli import app as app_module
from herramientas.conversational_cli import commands, session, theme, workbench
from herramientas.conversational_cli.app import MorgenTextualApp
from herramientas.conversational_cli.message_store import Confirmation
from herramientas.conversational_cli.workbench import CreateScreen, DocumentScreen, SettingsScreen
from herramientas.services.workspace_browser import WorkspaceBrowser


@pytest.fixture
def app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> MorgenTextualApp:
    for module in (bricks, config, paths, app_module, commands, session):
        monkeypatch.setattr(module, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths, "PROYECTOS_DIR", tmp_path / "proyectos")
    monkeypatch.setattr(config, "PROYECTOS_DIR", tmp_path / "proyectos")
    monkeypatch.setattr(workbench, "WorkspaceBrowser", lambda: WorkspaceBrowser(tmp_path))
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    monkeypatch.setenv("LLM_MODEL", "mock")
    monkeypatch.setenv("LLM_FALLBACK_PROVIDER", "")
    monkeypatch.setenv("LLM_LOCAL_FALLBACK_ENABLED", "false")
    monkeypatch.setenv("MORGENSTERN_THEME", "oscuro")
    monkeypatch.chdir(tmp_path)
    return MorgenTextualApp(llm_provider="mock")


@pytest.mark.asyncio
async def test_new_project_form_preview_accept_and_tree(
    app: MorgenTextualApp, tmp_path: Path
) -> None:
    async with app.run_test(size=(130, 45)) as pilot:
        await pilot.click("#workspace-new")
        assert isinstance(app.screen, CreateScreen)
        app.screen.query_one("#create-title", Input).value = "Manual de prueba"
        app.screen.query_one("#create-slug", Input).value = "manual"
        app.screen.query_one("#create-schema", Select).value = "manual_tecnico"
        await pilot.click("#create-preview")
        await pilot.pause()
        assert not (tmp_path / "proyectos" / "manual").exists()
        assert len(app.session.store.pending_confirmations) == 1
        assert app.query_one("#approval-bar").display
        await pilot.click("#approval-accept")
        await pilot.pause()
        assert app.session.project == "manual"
        assert not app.session.store.pending_confirmations
        assert (tmp_path / "proyectos" / "manual" / "config_proyecto.md").exists()
        assert app.workspace.query_one(Tree).root.children
        assert "Manual técnico" in str(
            app.workspace.query_one("#workspace-summary", Static).render()
        )


@pytest.mark.asyncio
async def test_create_root_level_and_open_document(app: MorgenTextualApp) -> None:
    project = bricks.init_proyecto("manual", tipo_obra="manual_tecnico")
    async with app.run_test(size=(130, 45)) as pilot:
        app._on_project_selected("manual")
        await pilot.pause()
        await pilot.click("#workspace-node")
        app.screen.query_one("#create-title", Input).value = "Introducción"
        app.screen.query_one("#create-slug", Input).value = "001_inicio"
        await pilot.click("#create-preview")
        await pilot.pause()
        await pilot.click("#approval-accept")
        await pilot.pause()
        assert (project / "partes" / "001_inicio").is_dir()
        entry = app.workspace.browser.entry(project / "config_proyecto.md")
        await app.on_workspace_panel_selected(workbench.WorkspacePanel.Selected(entry))
        await pilot.pause()
        assert isinstance(app.screen, DocumentScreen)
        assert not app.session.store.last_assistant_message()
        await pilot.click("#document-attach")
        await pilot.pause()
        assert '@"' in app.input_box.text
        assert "config_proyecto.md" in app.input_box.text
        assert not app.busy


@pytest.mark.asyncio
async def test_settings_apply_and_cancel(app: MorgenTextualApp, tmp_path: Path) -> None:
    async with app.run_test(size=(130, 45)) as pilot:
        await pilot.click("#toolbar-settings")
        assert isinstance(app.screen, SettingsScreen)
        app.screen.query_one("#settings-theme", Select).value = "claro"
        await pilot.click("#settings-apply")
        await pilot.pause()
        assert theme.current_theme() == "claro"
        assert not (tmp_path / ".env").exists()
        app.action_show_settings()
        await pilot.pause()
        app.screen.query_one("#settings-theme", Select).value = "oscuro"
        await pilot.press("escape")
        assert theme.current_theme() == "claro"
    theme.set_theme("oscuro")


@pytest.mark.asyncio
async def test_busy_blocks_context_and_preserves_draft(app: MorgenTextualApp) -> None:
    async with app.run_test() as pilot:
        app.input_box.text = "no perder este borrador"
        app.busy = True
        with patch.object(app.session, "set_active_project") as switch:
            app._on_project_selected("otro")
            switch.assert_not_called()
        await app.action_submit_input()
        assert app.input_box.text == "no perder este borrador"
        assert app.query_one("#composer-send", Button).disabled
        assert not app.query_one("#composer-stop", Button).disabled
        app.busy = False
        await pilot.pause()


@pytest.mark.asyncio
async def test_command_dispatch_serializes_and_remains_responsive(app: MorgenTextualApp) -> None:
    started = asyncio.Event()
    release = asyncio.Event()

    async def slow(*_args: object) -> None:
        started.set()
        await release.wait()

    async with app.run_test() as pilot:
        with patch.object(app_module, "execute_command", side_effect=slow) as execute:
            app.submit_command("/stream")
            app.submit_command("/build")
            await asyncio.wait_for(started.wait(), timeout=2)
            await pilot.pause()
            assert execute.call_count == 1
            app.action_cancel_generation()
            await pilot.pause()
            assert not app.busy


@pytest.mark.asyncio
async def test_pending_blocks_navigation_and_failed_accept_keeps_preview(
    app: MorgenTextualApp,
) -> None:
    bricks.init_proyecto("novela")
    async with app.run_test() as pilot:
        app._on_project_selected("novela")
        pending = Confirmation("create_artifact", "t1", "diff", {})
        app.session.add_pending_confirmation(pending)
        with patch.object(commands.ArtifactService, "aplicar", side_effect=OSError("disk full")):
            app.submit_command("/accept")
            await pilot.pause()
        assert app.session.store.pending_confirmations == [pending]
        await commands.execute_command(app._command_context, "/global", "")
        assert app.session.project == "novela"


@pytest.mark.asyncio
async def test_multiline_pastes_have_unique_ids(app: MorgenTextualApp) -> None:
    async with app.run_test() as pilot:
        await app.input_box._on_paste(Paste("uno\ndos"))
        await app.input_box._on_paste(Paste("tres\ncuatro"))
        assert app.input_box.expand_snippets(app.input_box.text) == "uno\ndostres\ncuatro"
        assert len(app.input_box._snippets) == 2
        await pilot.pause()


@pytest.mark.asyncio
async def test_tools_filter_uses_real_registry_and_compact_layout(app: MorgenTextualApp) -> None:
    async with app.run_test(size=(80, 30)) as pilot:
        assert not app.workspace.display
        await pilot.click("#toolbar-workspace")
        assert app.workspace.display
        app.action_show_tools()
        await pilot.pause()
        app.screen.query_one("#tools-filter", Input).value = "init_project"
        await pilot.pause()
        visible = [item for item in app.screen.query(".tool-description") if item.display]
        assert len(visible) == 1
        assert "init_project" in str(visible[0].render())


@pytest.mark.asyncio
async def test_settings_failure_keeps_client_and_env(app: MorgenTextualApp) -> None:
    async with app.run_test() as pilot:
        previous = app.session.llm_client
        with (
            patch.object(app_module, "save_settings", side_effect=OSError("read only")),
            pytest.raises(OSError),
        ):
            app._apply_settings(
                {"LLM_PROVIDER": "mock", "LLM_MODEL": "", "MORGENSTERN_THEME": "claro"}, True
            )
        assert app.session.llm_client is previous
        assert theme.current_theme() == "oscuro"
        await pilot.pause()


@pytest.mark.asyncio
async def test_mode_button_only_toggles_no_network(app: MorgenTextualApp) -> None:
    async with app.run_test() as pilot:
        app.agent_controller.run = AsyncMock()
        await pilot.click("#composer-mode")
        await pilot.pause()
        assert app.session.auto_mode
        app.agent_controller.run.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize("size", [(80, 24), (60, 20), (136, 45)])
async def test_settings_buttons_stay_visible(app: MorgenTextualApp, size: tuple[int, int]) -> None:
    async with app.run_test(size=size) as pilot:
        app.action_show_settings()
        await pilot.pause()
        apply = app.screen.query_one("#settings-apply", Button)
        assert apply.region.bottom <= size[1]
        assert apply.region.y >= 0
        assert await pilot.click("#settings-apply")
        await pilot.pause()
        assert not isinstance(app.screen, SettingsScreen)


@pytest.mark.asyncio
async def test_writing_command_cannot_be_detached_by_escape(app: MorgenTextualApp) -> None:
    release = asyncio.Event()

    async def slow(*_args: object) -> None:
        await release.wait()

    async with app.run_test() as pilot:
        with patch.object(app_module, "execute_command", side_effect=slow):
            app.submit_command("/export")
            await pilot.pause()
            assert app.query_one("#composer-stop", Button).disabled
            app.action_cancel_generation()
            assert app.busy
            release.set()
            await pilot.pause()
            assert not app.busy


@pytest.mark.asyncio
async def test_cancelled_generation_preserves_partial_response(app: MorgenTextualApp) -> None:
    started = asyncio.Event()

    async def partial(*_args: object, **kwargs: object) -> None:
        await kwargs["on_token"]("Texto parcial", "")
        started.set()
        await asyncio.Event().wait()

    async with app.run_test() as pilot:
        with patch.object(app.agent_controller, "run", side_effect=partial):
            app.input_box.text = "hola"
            await app.action_submit_input()
            await asyncio.wait_for(started.wait(), 2)
            app.action_cancel_generation()
            await pilot.pause()
        saved = app.session.store.last_assistant_message()
        assert saved and "Texto parcial" in saved and "interrumpida" in saved
        assert not app.busy
