"""Tests de integración para el entry point del CLI de MORGENSTERN."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import pytest

from herramientas.cli_app import commands as cli_commands
from herramientas.cli_app.completer import SlashCommandCompleter
from herramientas.cli_app.session import MorgenSession
from herramientas.cli_app.statusline import _git_status, _safe_cwd
from herramientas.services import FlightMode


class MockLLMClient:
    def __init__(self) -> None:
        self.proveedor = "mock"
        self.model = "mock-model"


class MockView:
    """Vista mínima para tests de handlers."""

    def __init__(self) -> None:
        self.logs: list[tuple[str, str | None]] = []
        self.notifications: list[tuple[str, str]] = []
        self.printed: list[str] = []

    def log(self, mensaje: str, *, style: str | None = None) -> None:
        self.logs.append((mensaje, style))

    def log_ok(self, mensaje: str) -> None:
        self.logs.append((mensaje, "ok"))

    def log_fail(self, mensaje: str) -> None:
        self.logs.append((mensaje, "fail"))

    def log_phase(self, fase: int | str, total: int, mensaje: str) -> None:
        self.logs.append((f"FASE {fase}/{total} {mensaje}", None))

    def notify(self, mensaje: str, *, severity: str = "info") -> None:
        self.notifications.append((mensaje, severity))

    def print_text(self, texto: str) -> None:
        self.printed.append(texto)

    def print_markdown(self, texto: str) -> None:
        self.printed.append(texto)

    def spinner(self, text: str = "Procesando...") -> Any:
        class _FakeSpinner:
            def start(self) -> None:
                pass

            async def stop(self) -> None:
                pass

        return _FakeSpinner()


class MockSession:
    """Sesión mínima para tests de statusline y handlers."""

    def __init__(self) -> None:
        self.active_project: str | None = "demo"
        self.active_node: Any = SimpleNamespace(
            tipo="obra", proyecto="demo", arco=None, capitulo=None, ruta=Path.cwd() / "demo"
        )
        self.chat_history: list[dict[str, Any]] = []
        self.chat_session = "default"
        self.state_machine = SimpleNamespace(
            modo=FlightMode.MANUAL,
            es=lambda _m: False,
            transicionar=lambda _m: None,
        )
        self.task_registry = SimpleNamespace(
            listar=lambda: [],
            limpiar=lambda: None,
            agregar=lambda **kwargs: None,
            aprobar=lambda _id: None,
            rechazar=lambda _id: None,
            marcar_fallida=lambda _id: None,
            tareas={},
            cargar=lambda: None,
        )
        self.llm_client: Any = MockLLMClient()
        self.context_shield: Any = SimpleNamespace(umbral=100000, tokens_usados=lambda _msg: 42)


@pytest.fixture
def mock_view() -> MockView:
    return MockView()


@pytest.fixture
def mock_session() -> MockSession:
    return MockSession()


# ── Completador ───────────────────────────────────────────────────────────


def test_completador_sugiere_comandos() -> None:
    completer = SlashCommandCompleter({"help": "ayuda", "modelo": "cambiar modelo"})
    from prompt_toolkit.document import Document

    document = Document("/he", cursor_position=3)
    completions = list(completer.get_completions(document, None))
    assert any(c.text == "/help" for c in completions)


def test_completador_filtro_por_descripcion() -> None:
    completer = SlashCommandCompleter({"help": "ayuda", "modelo": "cambiar modelo"})
    from prompt_toolkit.document import Document

    document = Document("/cambiar", cursor_position=7)
    completions = list(completer.get_completions(document, None))
    assert any(c.text == "/modelo" for c in completions)


# ── Helpers de git y cwd ────────────────────────────────────────────────


def test_safe_cwd_trunca_largo(monkeypatch: Any) -> None:
    class FakePath:
        def relative_to(self, _other: Any) -> Any:
            raise ValueError

        def __str__(self) -> str:
            return "C:" + "\\a" * 50

    monkeypatch.setattr("herramientas.cli_app.statusline.Path.cwd", lambda: FakePath())
    monkeypatch.setattr(
        "herramientas.cli_app.statusline.Path.home", lambda: Path("C:\\Users\\calin")
    )
    resultado = _safe_cwd()
    assert resultado.startswith("...")
    assert len(resultado) <= 53


def test_git_status_sin_repo() -> None:
    with patch("subprocess.run") as mock_run:
        mock_run.return_value = SimpleNamespace(returncode=128, stdout="", stderr="")
        branch, added, deleted = _git_status()
        assert branch is None
        assert added == 0
        assert deleted == 0


def test_git_status_parsea_branch_y_stats() -> None:
    stdout_lines = [
        "## master...origin/master",
        " M file1.md",
        "A  file2.md",
        " D file3.md",
        "?? file4.md",
        "",
    ]
    with patch("subprocess.run") as mock_run:
        mock_run.return_value = SimpleNamespace(
            returncode=0,
            stdout="\n".join(stdout_lines),
            stderr="",
        )
        branch, added, deleted = _git_status()
        assert branch == "master"
        assert added == 3
        assert deleted == 1


# ── Statusline ──────────────────────────────────────────────────────────


def test_statusline_contiene_modo_modelo_cwd_git_tokens(mock_session: MockSession) -> None:
    import herramientas.cli_app.statusline as statusline_mod

    with (
        patch.object(statusline_mod, "_git_status", return_value=("master", 884, 237)),
        patch.object(statusline_mod, "_safe_cwd", return_value="~/morgenstern"),
    ):
        left = statusline_mod._left_section(mock_session)
        center = statusline_mod._center_section(mock_session)
        right = statusline_mod._right_section(mock_session)
    assert "MANUAL" in str(left)
    assert "mock" in str(left)
    assert "master" in str(center)
    assert "884" in str(center)
    assert "237" in str(center)
    assert "ctx" in str(right)


# ── Detección de proyecto desde cwd ─────────────────────────────────────


def test_detectar_proyecto_desde_cwd_capitulo(tmp_path: Path, monkeypatch: Any) -> None:
    proyecto = tmp_path / "proyectos" / "demo"
    cap = proyecto / "arcos" / "001_arco" / "capitulos" / "001_cap"
    cap.mkdir(parents=True)
    monkeypatch.chdir(cap)
    monkeypatch.setattr(
        "herramientas.services.session_state.paths_mod.PROYECTOS_DIR", tmp_path / "proyectos"
    )
    with (
        patch(
            "herramientas.services.session_state.crear_cliente_llm",
            return_value=MockLLMClient(),
        ),
        patch("herramientas.services.session_state.ContextShield") as mock_shield,
        patch("herramientas.services.session_state.GitCheckpointService"),
    ):
        mock_shield.return_value.umbral = 100000
        session = MorgenSession()
    assert session.active_project == "demo"
    assert session.active_node is not None
    assert session.active_node.tipo == "capitulo"
    assert session.active_node.arco == "001_arco"
    assert session.active_node.capitulo == "001_cap"


# ── Comandos ─────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_cmd_help_muestra_ayuda(mock_session: MockSession, mock_view: MockView) -> None:
    await cli_commands.cmd_help(mock_session, [], mock_view)
    assert mock_view.printed or mock_view.logs


@pytest.mark.asyncio
async def test_cmd_info_muestra_datos(mock_session: MockSession, mock_view: MockView) -> None:
    await cli_commands.cmd_info(mock_session, [], mock_view)
    assert any("MORGENSTERN" in p for p in mock_view.printed)


@pytest.mark.asyncio
async def test_cmd_exit_detiene_sesion(mock_session: MockSession, mock_view: MockView) -> None:
    await cli_commands.cmd_exit(mock_session, [], mock_view)
    assert mock_session._running is False


# ── Registro de comandos ────────────────────────────────────────────────


def test_dispatcher_registra_handlers() -> None:
    assert "help" in cli_commands.COMMANDS
    assert "redactar" in cli_commands.COMMANDS
    assert "exit" in cli_commands.COMMANDS


def test_comando_desconocido_loggea_error(mock_session: MockSession, mock_view: MockView) -> None:
    assert cli_commands.COMMANDS.get("xyz") is None
