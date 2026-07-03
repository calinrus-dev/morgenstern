"""Tests para los controladores de comandos slash de la TUI."""

from __future__ import annotations

import asyncio
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

import herramientas.tui.command_handlers as ch
from herramientas.services import CostSnapshot, FlightMode
from herramientas.services.models import Artifact
from herramientas.services.slash_command_dispatcher import SlashCommandDispatcher
from herramientas.tui.command_handlers import TUICommandHandlers


def _async(func: Any) -> Any:
    """Envuelve una función síncrona para devolver una coroutine."""

    async def _wrapper(*args: Any, **kwargs: Any) -> Any:
        return func(*args, **kwargs)

    return _wrapper


def _make_node(
    tipo: str = "obra",
    proyecto: str | None = "demo",
    arco: str | None = None,
    capitulo: str | None = None,
    ruta: Path | None = None,
) -> Any:
    return SimpleNamespace(
        tipo=tipo,
        proyecto=proyecto,
        arco=arco,
        capitulo=capitulo,
        ruta=ruta,
    )


class MockStateMachine:
    """StateMachine de juguete para los handlers."""

    def __init__(self) -> None:
        self._modo = FlightMode.MANUAL

    @property
    def modo(self) -> FlightMode:
        return self._modo

    def es(self, modo: FlightMode) -> bool:
        return self._modo == modo

    def transicionar(self, modo: FlightMode) -> None:
        self._modo = modo


class MockTaskRegistry:
    """TaskRegistry de juguete para los handlers."""

    def __init__(self) -> None:
        self._tareas: list[dict[str, Any]] = []

    def limpiar(self) -> None:
        self._tareas.clear()

    def agregar(self, **kwargs: Any) -> None:
        self._tareas.append(kwargs)

    def listar(self) -> list[dict[str, Any]]:
        return self._tareas

    def pendientes_aprobadas(self) -> list[dict[str, Any]]:
        return [t for t in self._tareas if t.get("status") == "approved"]

    def marcar_fallida(self, _task_id: str) -> None:
        pass

    def aprobar(self, _task_id: str) -> None:
        pass

    def rechazar(self, _task_id: str) -> None:
        pass


class _MockChatManager:
    """Mock de ChatManager que delega en MockApp."""

    def __init__(self, app: MockApp) -> None:
        self.app = app

    def _chat_nuevo(self, args: list[str]) -> None:
        self.app.subcomandos_chat["nuevo"] = args

    def _chat_listar(self, args: list[str]) -> None:
        self.app.subcomandos_chat["listar"] = args

    def _chat_cargar(self, args: list[str]) -> None:
        self.app.subcomandos_chat["cargar"] = args

    def _chat_borrar(self, args: list[str]) -> None:
        self.app.subcomandos_chat["borrar"] = args

    def _chat_renombrar(self, args: list[str]) -> None:
        self.app.subcomandos_chat["renombrar"] = args

    def _requiere_cap_chat(self) -> bool:
        return self.app._requiere_cap_chat()

    def _cargar_chat_activo(self) -> None:
        self.app._cargar_chat_activo()

    def _guardar_chat_activo(self) -> None:
        self.app._guardar_chat_activo()

    async def _enviar_chat(self, mensaje: str) -> None:
        await self.app._enviar_chat(mensaje)

    async def _enviar_chat_stream(self, mensaje: str) -> None:
        await self.app._enviar_chat_stream(mensaje)

    async def _compactar_memoria_si_necesario(self) -> None:
        await self.app._compactar_memoria_si_necesario()


class _MockExplorerManager:
    """Mock de ExplorerManager que delega en MockApp."""

    def __init__(self, app: MockApp) -> None:
        self.app = app

    def _cargar_explorador(self) -> None:
        self.app._cargar_explorador()

    def _walk_tree(self, nodo: Any) -> list[Any]:
        return self.app._walk_tree(nodo)


class MockApp:
    """Mock completo de MorgensternTUI para testar handlers."""

    def __init__(self, tmp_path: Path | None = None) -> None:
        self.logs: list[str] = []
        self.notifications: list[tuple[str, dict[str, Any]]] = []
        self.tabs: list[str] = []
        self.visor_text: str = ""
        self.ayuda_mostrada = False
        self.dark = False
        self.consola_cleared = False
        self.chat_log_cleared = False
        self.guardado = False
        self.compactado = False
        self.cargado_chat = False
        self.todo_list_mostrada = False
        self.ejecutar_tareas_auto = False
        self.tarea_con_progreso_llamado = False
        self.adjuntado = False
        self.chat_enviados: list[str] = []
        self.chat_stream_enviados: list[str] = []
        self.subcomandos_chat: dict[str, list[str]] = {}
        self.mostrados: list[Path] = []
        self.aplicados: list[str] = []
        self.rechazados: list[str] = []
        self.focused_text: str | None = None
        self.screens: list[tuple[Any, Any]] = []
        self.chat_history: list[dict[str, Any]] = [{"rol": "system", "mensaje": "hola"}]
        self.chat_session = "default"
        self.active_project: str | None = "demo"
        self.active_node: Any = _make_node("obra", "demo")
        self.state_machine = MockStateMachine()
        self.task_registry = MockTaskRegistry()
        self._autopilot_worker: Any | None = None
        self._tmp_path = tmp_path or Path("/tmp/mock")
        self._tasks: list[Any] = []
        self._widgets = self._build_widgets()
        # Delegación compatible con action_handlers introducido en app.py.
        self.action_handlers = self
        self.chat_manager = _MockChatManager(self)
        self.explorer_manager = _MockExplorerManager(self)

    def _build_widgets(self) -> dict[str, Any]:
        consola = SimpleNamespace(
            clear=lambda: setattr(self, "consola_cleared", True),
            write=lambda _t: None,
        )
        chat_log = SimpleNamespace(
            clear=lambda: setattr(self, "chat_log_cleared", True),
            write=lambda _t: None,
        )
        chat_panel = SimpleNamespace(
            query_one=lambda _sel, _type=None: chat_log,
        )
        visor = SimpleNamespace(update=lambda t: setattr(self, "visor_text", t))
        chat_input = SimpleNamespace(
            adjuntar_archivo=_async(lambda: setattr(self, "adjuntado", True)),
            focus=lambda: None,
            value="",
        )

        root = _make_tree_node(
            "Proyectos",
            [
                _make_tree_node("demo"),
                _make_tree_node("001_cap"),
            ],
        )
        tree = SimpleNamespace(
            root=root,
            select_node=lambda n: setattr(n, "selected", True),
        )
        explorador = SimpleNamespace(query_one=lambda _sel, _type=None: tree)
        command_input = SimpleNamespace(value="", focus=lambda: None)

        return {
            "#consola": consola,
            "#chat-panel": chat_panel,
            "#chat-log": chat_log,
            "#visor": visor,
            "#chat-input": chat_input,
            "#explorador": explorador,
            "#explorador-arbol": tree,
            "#command-input": command_input,
        }

    def _log(self, mensaje: str) -> None:
        self.logs.append(mensaje)

    def notify(self, mensaje: str, **kwargs: Any) -> None:
        self.notifications.append((mensaje, kwargs))

    def action_tab(self, tab_id: str) -> None:
        self.tabs.append(tab_id)

    def _mostrar_ayuda(self) -> None:
        self.ayuda_mostrada = True

    def _cargar_explorador(self) -> None:
        self.logs.append("explorador recargado")

    def query_one(self, selector: str, _type: Any = None) -> Any:
        return self._widgets.get(
            selector,
            SimpleNamespace(
                update=lambda _t: None,
                clear=lambda: None,
                write=lambda _t: None,
            ),
        )

    def _walk_tree(self, nodo: Any) -> list[Any]:
        resultado = [nodo]
        for hijo in getattr(nodo, "children", []):
            resultado.extend(self._walk_tree(hijo))
        return resultado

    def push_screen(self, screen: Any, callback: Any = None) -> None:
        self.screens.append((screen, callback))

    def call_later(self, fn: Any, *args: Any, **kwargs: Any) -> None:
        fn(*args, **kwargs)

    def _ruta_system_prompt(self, _proyecto: str | None = None) -> Path:
        return self._tmp_path / "prompt.md"

    def _cargar_system_prompt(self) -> str:
        return "prompt inicial"

    def _mostrar_archivo(self, ruta: Path) -> None:
        self.mostrados.append(ruta)

    def _requiere_cap_chat(self) -> bool:
        if not self.active_node or not self.active_node.capitulo:
            self.notify(
                "Selecciona un capítulo para gestionar sesiones de chat.",
                title="Chat",
                severity="warning",
            )
            return False
        return True

    def _cargar_chat_activo(self) -> None:
        self.cargado_chat = True

    def _guardar_chat_activo(self) -> None:
        self.guardado = True

    def _actualizar_status_bar(self) -> None:
        pass

    def _aplicar_artefacto(self, task_id: str) -> None:
        self.aplicados.append(task_id)

    def _rechazar_artefacto(self, task_id: str) -> None:
        self.rechazados.append(task_id)

    def _focus_command_with_text(self, texto: str) -> None:
        self.focused_text = texto

    def _mostrar_todo_list(self) -> None:
        self.todo_list_mostrada = True

    async def _exportar_capitulo(
        self, proyecto: str, arco: str, capitulo: str, formato: str
    ) -> None:
        self.logs.append(f"exportar cap {proyecto}/{arco}/{capitulo} {formato}")

    async def _exportar_arco(self, proyecto: str, arco: str, formato: str) -> None:
        self.logs.append(f"exportar arco {proyecto}/{arco} {formato}")

    async def _exportar_obra(self, proyecto: str, formato: str) -> None:
        self.logs.append(f"exportar obra {proyecto} {formato}")

    async def _tarea_con_progreso(self, task: Any) -> None:
        self.tarea_con_progreso_llamado = True
        await task

    async def _ejecutar_tareas_auto(self) -> None:
        self.ejecutar_tareas_auto = True

    async def _enviar_chat(self, mensaje: str) -> None:
        self.chat_enviados.append(mensaje)

    async def _enviar_chat_stream(self, mensaje: str) -> None:
        self.chat_stream_enviados.append(mensaje)

    async def _compactar_memoria_si_necesario(self) -> None:
        self.compactado = True

    def _chat_nuevo(self, args: list[str]) -> None:
        self.subcomandos_chat["nuevo"] = args

    def _chat_listar(self, args: list[str]) -> None:
        self.subcomandos_chat["listar"] = args

    def _chat_cargar(self, args: list[str]) -> None:
        self.subcomandos_chat["cargar"] = args

    def _chat_borrar(self, args: list[str]) -> None:
        self.subcomandos_chat["borrar"] = args

    def _chat_renombrar(self, args: list[str]) -> None:
        self.subcomandos_chat["renombrar"] = args

    def action_redactar(self) -> None:
        self.logs.append("action_redactar")

    def action_auditar(self) -> None:
        self.logs.append("action_auditar")

    def action_compilar(self) -> None:
        self.logs.append("action_compilar")

    def action_validar(self) -> None:
        self.logs.append("action_validar")

    def action_audio(self) -> None:
        self.logs.append("action_audio")

    def action_video(self) -> None:
        self.logs.append("action_video")

    def action_inyectar(self) -> None:
        self.logs.append("action_inyectar")


def _make_tree_node(label_text: str, children: list[Any] | None = None) -> Any:
    label = SimpleNamespace(plain=label_text)
    nodo = SimpleNamespace(
        label=label,
        children=children or [],
        expanded=False,
        selected=False,
    )
    nodo.expand = lambda: setattr(nodo, "expanded", True)
    return nodo


@pytest.fixture
def mock_app(tmp_path: Path) -> MockApp:
    return MockApp(tmp_path)


@pytest.fixture
def handlers(mock_app: MockApp) -> TUICommandHandlers:
    return TUICommandHandlers(mock_app)


@pytest.fixture
def capture_tasks(monkeypatch: Any, mock_app: MockApp) -> None:
    """Captura las tareas creadas por asyncio.create_task en el módulo."""

    def fake_create_task(coro: Any) -> Any:
        mock_app._tasks.append(coro)
        return SimpleNamespace(cancel=lambda: None)

    monkeypatch.setattr(ch.asyncio, "create_task", fake_create_task)


async def _run_tasks(mock_app: MockApp) -> None:
    if mock_app._tasks:
        await asyncio.gather(*mock_app._tasks, return_exceptions=True)
        mock_app._tasks.clear()


@pytest.fixture
def fake_paths(tmp_path: Path, monkeypatch: Any) -> Any:
    class FakePaths:
        ROOT_DIR = tmp_path
        PROYECTOS_DIR = tmp_path / "proyectos"

        @staticmethod
        def ruta_proyecto(slug: str) -> Path:
            return tmp_path / "proyectos" / slug

    monkeypatch.setattr(ch, "paths_mod", FakePaths())
    return FakePaths


@pytest.fixture
def fake_tui_services(monkeypatch: Any) -> Any:
    class FakeTUIServices:
        @staticmethod
        def servicio_init_proyecto(slug: str, nombre: str | None = None) -> Path:
            return Path(f"/tmp/{slug}")

        @staticmethod
        def servicio_crear_arco(proyecto: str, slug: str, titulo: str) -> Path:
            return Path(f"/tmp/{proyecto}/{slug}")

        @staticmethod
        def servicio_crear_capitulo(
            proyecto: str, arco: str, slug: str, titulo: str
        ) -> Path:
            return Path(f"/tmp/{proyecto}/{arco}/{slug}")

        @staticmethod
        def servicio_crear_personaje(proyecto: str, nombre: str, rol: str) -> Path:
            return Path(f"/tmp/{proyecto}/personajes/{nombre}")

    monkeypatch.setattr(ch, "tui_services", FakeTUIServices())
    return FakeTUIServices


@pytest.fixture
def fake_artifact_service(monkeypatch: Any) -> Any:
    class FakeArtifactService:
        def __init__(self, proyecto: str) -> None:
            self.proyecto = proyecto

        def listar_artefactos(self) -> list[Artifact]:
            return []

        def modificar(self, task_id: str, feedback: str) -> Path:
            return Path(f"/tmp/{task_id}/feedback.md")

        def revertir(self, task_id: str) -> Path:
            return Path(f"/tmp/{task_id}/prev.md")

    monkeypatch.setattr(ch, "ArtifactService", FakeArtifactService)
    return FakeArtifactService


@pytest.fixture
def fake_artifact_service_con_datos(monkeypatch: Any) -> Any:
    class FakeArtifactServiceConDatos:
        def __init__(self, proyecto: str) -> None:
            self.proyecto = proyecto

        def listar_artefactos(self) -> list[Artifact]:
            return [
                Artifact(
                    task_id="t1",
                    proyecto=self.proyecto,
                    arco="001_arco",
                    capitulo="001_cap",
                    tipo="redaccion",
                    ruta_staging=Path("/tmp/staging/t1"),
                    ruta_diff=None,
                    ruta_meta=Path("/tmp/staging/t1/meta.json"),
                ),
            ]

    monkeypatch.setattr(ch, "ArtifactService", FakeArtifactServiceConDatos)
    return FakeArtifactServiceConDatos


@pytest.fixture
def fake_dashboard_service(monkeypatch: Any) -> Any:
    class FakeDashboardService:
        def __init__(
            self, proyecto: str, task_registry: Any | None = None
        ) -> None:
            self.proyecto = proyecto

        def estado_proyecto(self) -> dict[str, Any]:
            return {
                "proyecto": self.proyecto,
                "capitulos_total": 2,
                "capitulos_con_texto": 1,
                "progreso_porcentaje": 50.0,
                "palabras_totales": 100,
                "artefactos_en_staging": 0,
                "tareas_pendientes_aprobadas": 0,
                "detalle_arcos": [
                    {
                        "nombre": "001_arco",
                        "total": 2,
                        "con_texto": 1,
                        "progreso": 50.0,
                        "palabras": 100,
                    },
                ],
            }

        def resumen_costes(self) -> CostSnapshot:
            return CostSnapshot(
                tokens_entrada=10,
                tokens_salida=20,
                dinero_quemado_usd=0.5,
                iteraciones=3,
                presupuesto_usd=10.0,
            )

    monkeypatch.setattr(ch, "DashboardService", FakeDashboardService)
    return FakeDashboardService


@pytest.fixture
def fake_system_screen(monkeypatch: Any) -> Any:
    class FakeSystemPromptScreen:
        def __init__(self, ruta: Path, contenido_inicial: str) -> None:
            self.ruta = ruta
            self.contenido_inicial = contenido_inicial

    monkeypatch.setattr(ch, "SystemPromptScreen", FakeSystemPromptScreen)
    return FakeSystemPromptScreen


@pytest.fixture
def fake_session_screen(monkeypatch: Any) -> Any:
    class FakeSessionSelectScreen:
        def __init__(self, app_instance: Any) -> None:
            self.app_instance = app_instance

    monkeypatch.setattr(ch, "SessionSelectScreen", FakeSessionSelectScreen)
    return FakeSessionSelectScreen


@pytest.fixture
def fake_dashboard_screen(monkeypatch: Any) -> Any:
    class FakeDashboardScreen:
        def __init__(self, proyecto: str) -> None:
            self.proyecto = proyecto

    monkeypatch.setattr(ch, "DashboardScreen", FakeDashboardScreen)
    return FakeDashboardScreen


@pytest.fixture
def fake_demo_tester(monkeypatch: Any) -> Any:
    from herramientas.services import demo_tester as dt

    async def _ok(on_log_fn: Any | None = None) -> tuple[bool, str]:
        if on_log_fn:
            on_log_fn("demo log")
        return True, "ok"

    async def _ko(on_log_fn: Any | None = None) -> tuple[bool, str]:
        return False, "fallo"

    monkeypatch.setattr(dt, "ejecutar_demo_completo", _ok)
    return dt


# ── Tests existentes y smoke ──────────────────────────────────────────


def test_handlers_tienen_metodos_cmd(handlers: TUICommandHandlers) -> None:
    nombres = [name for name in dir(handlers) if name.startswith("_cmd_")]
    assert "_cmd_help" in nombres
    assert "_cmd_clear" in nombres
    assert "_cmd_tema" in nombres
    assert "_cmd_exportar" in nombres


def test_dispatcher_con_handlers_registra_comandos(mock_app: MockApp) -> None:
    dispatcher = SlashCommandDispatcher(TUICommandHandlers(mock_app))
    comandos = dispatcher.commands()
    assert "help" in comandos
    assert "clear" in comandos
    assert "tema" in comandos
    assert "exportar" in comandos


def test_cmd_help_delega_en_app(handlers: TUICommandHandlers, mock_app: MockApp) -> None:
    handlers._cmd_help([])
    assert mock_app.ayuda_mostrada is True


def test_cmd_clear_delega_en_app(handlers: TUICommandHandlers, mock_app: MockApp) -> None:
    handlers._cmd_clear([])
    assert mock_app.consola_cleared is True


def test_cmd_limpiar_chat_delega_en_app(
    handlers: TUICommandHandlers, mock_app: MockApp
) -> None:
    handlers._cmd_limpiar_chat([])
    assert mock_app.chat_history == []
    assert mock_app.chat_log_cleared is True


def test_cmd_tema_alterna_dark(handlers: TUICommandHandlers, mock_app: MockApp) -> None:
    assert mock_app.dark is False
    handlers._cmd_tema([])
    assert mock_app.dark is True
    assert any("Tema cambiado" in msg for msg, _ in mock_app.notifications)


def test_cmd_reload_recarga_explorador(
    handlers: TUICommandHandlers, mock_app: MockApp
) -> None:
    handlers._cmd_reload([])
    assert "explorador recargado" in mock_app.logs


# ── Bricks ────────────────────────────────────────────────────────────


def test_cmd_init_sin_args(handlers: TUICommandHandlers, mock_app: MockApp) -> None:
    handlers._cmd_init([])
    assert any("Uso: /init" in msg for msg in mock_app.logs)


def test_cmd_init_crea_proyecto(
    handlers: TUICommandHandlers,
    mock_app: MockApp,
    fake_tui_services: Any,
) -> None:
    handlers._cmd_init(["nuevo"])
    assert any("Proyecto creado" in msg for msg, _ in mock_app.notifications)
    assert "explorador recargado" in mock_app.logs


def test_cmd_init_con_nombre(
    handlers: TUICommandHandlers,
    mock_app: MockApp,
    fake_tui_services: Any,
) -> None:
    handlers._cmd_init(["nuevo", "--nombre", "Nombre Largo"])
    assert any("Proyecto creado" in msg for msg, _ in mock_app.notifications)


def test_cmd_init_error(
    handlers: TUICommandHandlers,
    mock_app: MockApp,
    monkeypatch: Any,
) -> None:
    class Boom:
        @staticmethod
        def servicio_init_proyecto(*_args: Any, **_kwargs: Any) -> Path:
            raise RuntimeError("boom")

        @staticmethod
        def servicio_crear_arco(*_args: Any, **_kwargs: Any) -> Path:
            raise RuntimeError("boom")

        @staticmethod
        def servicio_crear_capitulo(*_args: Any, **_kwargs: Any) -> Path:
            raise RuntimeError("boom")

        @staticmethod
        def servicio_crear_personaje(*_args: Any, **_kwargs: Any) -> Path:
            raise RuntimeError("boom")

    monkeypatch.setattr(ch, "tui_services", Boom())
    handlers._cmd_init(["x"])
    assert any("Error creando proyecto" in msg for msg, _ in mock_app.notifications)


def test_cmd_arco_sin_args(handlers: TUICommandHandlers, mock_app: MockApp) -> None:
    handlers._cmd_arco(["proy"])
    assert any("Uso: /arco" in msg for msg in mock_app.logs)


def test_cmd_arco_ok(
    handlers: TUICommandHandlers,
    mock_app: MockApp,
    fake_tui_services: Any,
) -> None:
    handlers._cmd_arco(["proy", "acto_2", "Acto", "2"])
    assert any("Arco creado" in msg for msg, _ in mock_app.notifications)
    assert "explorador recargado" in mock_app.logs


def test_cmd_capitulo_sin_args(handlers: TUICommandHandlers, mock_app: MockApp) -> None:
    handlers._cmd_capitulo(["proy", "arco"])
    assert any("Uso: /capitulo" in msg for msg in mock_app.logs)


def test_cmd_capitulo_ok(
    handlers: TUICommandHandlers,
    mock_app: MockApp,
    fake_tui_services: Any,
) -> None:
    handlers._cmd_capitulo(["proy", "001_arco", "cap_01", "Cap", "1"])
    assert any("Capítulo creado" in msg for msg, _ in mock_app.notifications)


def test_cmd_personaje_sin_args(handlers: TUICommandHandlers, mock_app: MockApp) -> None:
    handlers._cmd_personaje([])
    assert any("Uso: /personaje" in msg for msg in mock_app.logs)


def test_cmd_personaje_ok(
    handlers: TUICommandHandlers,
    mock_app: MockApp,
    fake_tui_services: Any,
) -> None:
    handlers._cmd_personaje(["proy", "Vlad"])
    assert any("Personaje creado" in msg for msg, _ in mock_app.notifications)


def test_cmd_personaje_con_rol(
    handlers: TUICommandHandlers,
    mock_app: MockApp,
    fake_tui_services: Any,
) -> None:
    handlers._cmd_personaje(["proy", "Vlad", "--rol", "protagonista"])
    assert any("Personaje creado" in msg for msg, _ in mock_app.notifications)


# ── Edición ───────────────────────────────────────────────────────────


def test_cmd_system_abre_editor(
    handlers: TUICommandHandlers,
    mock_app: MockApp,
    fake_system_screen: Any,
) -> None:
    handlers._cmd_system([])
    assert len(mock_app.screens) == 1
    screen, callback = mock_app.screens[0]
    assert isinstance(screen, fake_system_screen)
    callback("nuevo prompt")
    assert screen.ruta.exists()
    assert "nuevo prompt" in screen.ruta.read_text(encoding="utf-8")


def test_cmd_system_callback_vacio(
    handlers: TUICommandHandlers,
    mock_app: MockApp,
    fake_system_screen: Any,
) -> None:
    handlers._cmd_system([])
    _, callback = mock_app.screens[0]
    callback("")
    assert any("no puede estar vacío" in msg for msg, _ in mock_app.notifications)


def test_cmd_redactar(handlers: TUICommandHandlers, mock_app: MockApp) -> None:
    handlers._cmd_redactar([])
    assert "action_redactar" in mock_app.logs


def test_cmd_auditar(handlers: TUICommandHandlers, mock_app: MockApp) -> None:
    handlers._cmd_auditar([])
    assert "action_auditar" in mock_app.logs


def test_cmd_compilar(handlers: TUICommandHandlers, mock_app: MockApp) -> None:
    handlers._cmd_compilar([])
    assert "action_compilar" in mock_app.logs


def test_cmd_validar(handlers: TUICommandHandlers, mock_app: MockApp) -> None:
    handlers._cmd_validar([])
    assert "action_validar" in mock_app.logs


def test_cmd_audio(handlers: TUICommandHandlers, mock_app: MockApp) -> None:
    handlers._cmd_audio([])
    assert "action_audio" in mock_app.logs


def test_cmd_video(handlers: TUICommandHandlers, mock_app: MockApp) -> None:
    handlers._cmd_video([])
    assert "action_video" in mock_app.logs


def test_cmd_inyectar(handlers: TUICommandHandlers, mock_app: MockApp) -> None:
    handlers._cmd_inyectar([])
    assert "action_inyectar" in mock_app.logs


# ── Chat y sesiones ───────────────────────────────────────────────────


def test_cmd_chat_sin_args(handlers: TUICommandHandlers, mock_app: MockApp) -> None:
    handlers._cmd_chat([])
    assert any("Uso: /chat" in msg for msg, _ in mock_app.notifications)


@pytest.mark.asyncio
async def test_cmd_chat_subcomandos(
    handlers: TUICommandHandlers,
    mock_app: MockApp,
) -> None:
    handlers._cmd_chat(["nuevo", "foo"])
    handlers._cmd_chat(["listar"])
    handlers._cmd_chat(["cargar", "foo"])
    handlers._cmd_chat(["borrar", "foo"])
    handlers._cmd_chat(["renombrar", "a", "b"])
    assert mock_app.subcomandos_chat["nuevo"] == ["foo"]
    assert mock_app.subcomandos_chat["listar"] == []
    assert mock_app.subcomandos_chat["cargar"] == ["foo"]
    assert mock_app.subcomandos_chat["borrar"] == ["foo"]
    assert mock_app.subcomandos_chat["renombrar"] == ["a", "b"]


@pytest.mark.asyncio
async def test_cmd_chat_mensaje(
    handlers: TUICommandHandlers,
    mock_app: MockApp,
    capture_tasks: None,
) -> None:
    handlers._cmd_chat(["hola", "mundo"])
    await _run_tasks(mock_app)
    assert mock_app.chat_enviados == ["hola mundo"]


def test_cmd_stream_sin_args(handlers: TUICommandHandlers, mock_app: MockApp) -> None:
    handlers._cmd_stream([])
    assert any("Uso: /stream" in msg for msg, _ in mock_app.notifications)


@pytest.mark.asyncio
async def test_cmd_stream_mensaje(
    handlers: TUICommandHandlers,
    mock_app: MockApp,
    capture_tasks: None,
) -> None:
    handlers._cmd_stream(["hola", "stream"])
    await _run_tasks(mock_app)
    assert mock_app.chat_stream_enviados == ["hola stream"]


def test_cmd_sesiones_sin_capitulo(
    handlers: TUICommandHandlers, mock_app: MockApp
) -> None:
    mock_app.active_node = _make_node("obra", "demo")
    handlers._cmd_sesiones([])
    assert any("Selecciona un capítulo" in msg for msg, _ in mock_app.notifications)


def test_cmd_sesiones_abre_selector(
    handlers: TUICommandHandlers,
    mock_app: MockApp,
    fake_session_screen: Any,
) -> None:
    mock_app.active_node = _make_node("capitulo", "demo", "001_arco", "001_cap")
    handlers._cmd_sesiones([])
    assert len(mock_app.screens) == 1
    screen, callback = mock_app.screens[0]
    assert isinstance(screen, fake_session_screen)
    callback("nueva")
    assert mock_app.chat_session == "nueva"
    assert mock_app.cargado_chat is True


@pytest.mark.asyncio
async def test_cmd_adjuntar(
    handlers: TUICommandHandlers,
    mock_app: MockApp,
    capture_tasks: None,
) -> None:
    handlers._cmd_adjuntar([])
    await _run_tasks(mock_app)
    assert mock_app.adjuntado is True


# ── Consola y sesión ──────────────────────────────────────────────────


def test_cmd_guardar(handlers: TUICommandHandlers, mock_app: MockApp) -> None:
    handlers._cmd_guardar([])
    assert mock_app.guardado is True
    assert any("Chat guardado" in msg for msg, _ in mock_app.notifications)


@pytest.mark.asyncio
async def test_cmd_compactar(
    handlers: TUICommandHandlers,
    mock_app: MockApp,
    capture_tasks: None,
) -> None:
    handlers._cmd_compactar([])
    await _run_tasks(mock_app)
    assert mock_app.compactado is True


# ── Contexto ──────────────────────────────────────────────────────────


def test_cmd_find_sin_args(handlers: TUICommandHandlers, mock_app: MockApp) -> None:
    handlers._cmd_find([])
    assert any("Uso: /find" in msg for msg, _ in mock_app.notifications)


def test_cmd_find_con_match(handlers: TUICommandHandlers, mock_app: MockApp) -> None:
    handlers._cmd_find(["001_cap"])
    assert "explorador" in mock_app.tabs


def test_cmd_find_sin_match(handlers: TUICommandHandlers, mock_app: MockApp) -> None:
    handlers._cmd_find(["zzz_no_existe"])
    assert any("No se encontró" in msg for msg, _ in mock_app.notifications)


def test_cmd_resumen_sin_nodo(handlers: TUICommandHandlers, mock_app: MockApp) -> None:
    mock_app.active_node = None
    handlers._cmd_resumen([])
    assert any("Selecciona un proyecto" in msg for msg, _ in mock_app.notifications)


def test_cmd_resumen_capitulo(
    handlers: TUICommandHandlers,
    mock_app: MockApp,
    fake_paths: Any,
) -> None:
    mock_app.active_node = _make_node("capitulo", "demo", "001_arco", "001_cap")
    handlers._cmd_resumen([])
    assert mock_app.mostrados
    assert "resumen_capitulo.md" in str(mock_app.mostrados[0])
    assert "explorador" in mock_app.tabs


def test_cmd_resumen_arco(
    handlers: TUICommandHandlers,
    mock_app: MockApp,
    fake_paths: Any,
) -> None:
    mock_app.active_node = _make_node("arco", "demo", "001_arco")
    handlers._cmd_resumen([])
    assert "resumen_arco.md" in str(mock_app.mostrados[0])


def test_cmd_resumen_proyecto(
    handlers: TUICommandHandlers,
    mock_app: MockApp,
    fake_paths: Any,
) -> None:
    mock_app.active_node = _make_node("obra", "demo")
    handlers._cmd_resumen([])
    assert "config_proyecto.md" in str(mock_app.mostrados[0])


def test_cmd_personajes_sin_proyecto(
    handlers: TUICommandHandlers, mock_app: MockApp
) -> None:
    mock_app.active_project = None
    handlers._cmd_personajes([])
    assert any("Selecciona un proyecto" in msg for msg, _ in mock_app.notifications)


def test_cmd_personajes_vacio(
    handlers: TUICommandHandlers,
    mock_app: MockApp,
    fake_paths: Any,
) -> None:
    handlers._cmd_personajes([])
    assert any("No hay carpeta de personajes" in msg for msg in mock_app.logs)


def test_cmd_personajes_con_datos(
    handlers: TUICommandHandlers,
    mock_app: MockApp,
    fake_paths: Any,
) -> None:
    ruta = fake_paths.ROOT_DIR / "proyectos" / "demo" / "personajes"
    (ruta / "001_vlad").mkdir(parents=True)
    (ruta / "002_ana").mkdir(parents=True)
    handlers._cmd_personajes([])
    assert "001_vlad" in mock_app.visor_text
    assert "002_ana" in mock_app.visor_text


def test_cmd_mundo_sin_proyecto(
    handlers: TUICommandHandlers, mock_app: MockApp
) -> None:
    mock_app.active_project = None
    handlers._cmd_mundo([])
    assert any("Selecciona un proyecto" in msg for msg, _ in mock_app.notifications)


def test_cmd_mundo_vacio(
    handlers: TUICommandHandlers,
    mock_app: MockApp,
    fake_paths: Any,
) -> None:
    handlers._cmd_mundo([])
    assert any("No hay carpeta de mundo" in msg for msg in mock_app.logs)


def test_cmd_mundo_con_archivos(
    handlers: TUICommandHandlers,
    mock_app: MockApp,
    fake_paths: Any,
) -> None:
    ruta = fake_paths.ROOT_DIR / "proyectos" / "demo" / "mundo"
    ruta.mkdir(parents=True, exist_ok=True)
    (ruta / "reglas.md").write_text("# R", encoding="utf-8")
    handlers._cmd_mundo([])
    assert "reglas.md" in mock_app.visor_text


def test_cmd_config(handlers: TUICommandHandlers, mock_app: MockApp) -> None:
    handlers._cmd_config([])
    assert "CONFIGURACIÓN DE ENTORNO" in mock_app.visor_text


# ── Producción ────────────────────────────────────────────────────────


def test_cmd_exportar_sin_proyecto(
    handlers: TUICommandHandlers, mock_app: MockApp
) -> None:
    mock_app.active_project = None
    handlers._cmd_exportar([])
    assert any("Selecciona un proyecto" in msg for msg, _ in mock_app.notifications)


@pytest.mark.asyncio
async def test_cmd_exportar_capitulo(
    handlers: TUICommandHandlers,
    mock_app: MockApp,
    capture_tasks: None,
) -> None:
    mock_app.active_node = _make_node("capitulo", "demo", "001_arco", "001_cap")
    handlers._cmd_exportar(["capitulo", "epub"])
    await _run_tasks(mock_app)
    assert mock_app.tarea_con_progreso_llamado
    assert any("exportar cap" in msg for msg in mock_app.logs)


@pytest.mark.asyncio
async def test_cmd_exportar_arco(
    handlers: TUICommandHandlers,
    mock_app: MockApp,
    capture_tasks: None,
) -> None:
    mock_app.active_node = _make_node("arco", "demo", "001_arco")
    handlers._cmd_exportar(["arco", "md"])
    await _run_tasks(mock_app)
    assert any("exportar arco" in msg for msg in mock_app.logs)


@pytest.mark.asyncio
async def test_cmd_exportar_obra(
    handlers: TUICommandHandlers,
    mock_app: MockApp,
    capture_tasks: None,
) -> None:
    handlers._cmd_exportar([])
    await _run_tasks(mock_app)
    assert any("exportar obra" in msg for msg in mock_app.logs)


@pytest.mark.asyncio
async def test_cmd_exportar_markdown(
    handlers: TUICommandHandlers,
    mock_app: MockApp,
    capture_tasks: None,
) -> None:
    handlers._cmd_exportar(["markdown"])
    await _run_tasks(mock_app)
    assert any("exportar obra" in msg for msg in mock_app.logs)


@pytest.mark.asyncio
async def test_cmd_exportar_capitulo_sin_seleccion(
    handlers: TUICommandHandlers,
    mock_app: MockApp,
) -> None:
    mock_app.active_node = _make_node("obra", "demo")
    handlers._cmd_exportar(["capitulo"])
    assert any("Selecciona un capítulo" in msg for msg, _ in mock_app.notifications)


@pytest.mark.asyncio
async def test_cmd_exportar_arco_sin_seleccion(
    handlers: TUICommandHandlers,
    mock_app: MockApp,
) -> None:
    mock_app.active_node = _make_node("obra", "demo")
    handlers._cmd_exportar(["arco"])
    assert any("Selecciona un arco" in msg for msg, _ in mock_app.notifications)


# ── Artefactos y planificación ────────────────────────────────────────


def test_cmd_artefactos_sin_proyecto(
    handlers: TUICommandHandlers, mock_app: MockApp
) -> None:
    mock_app.active_project = None
    handlers._cmd_artefactos([])
    assert any("Selecciona un proyecto" in msg for msg, _ in mock_app.notifications)


def test_cmd_artefactos_vacio(
    handlers: TUICommandHandlers,
    mock_app: MockApp,
    fake_artifact_service: Any,
) -> None:
    handlers._cmd_artefactos([])
    assert any("No hay artefactos" in msg for msg in mock_app.logs)


def test_cmd_artefactos_con_datos(
    handlers: TUICommandHandlers,
    mock_app: MockApp,
    fake_artifact_service_con_datos: Any,
) -> None:
    handlers._cmd_artefactos([])
    assert any("t1" in msg for msg in mock_app.logs)


def test_cmd_aceptar_sin_args(
    handlers: TUICommandHandlers, mock_app: MockApp
) -> None:
    handlers._cmd_aceptar([])
    assert any("Uso: /aceptar" in msg for msg, _ in mock_app.notifications)


def test_cmd_aceptar_ok(
    handlers: TUICommandHandlers, mock_app: MockApp
) -> None:
    handlers._cmd_aceptar(["t1"])
    assert mock_app.aplicados == ["t1"]


def test_cmd_denegar_sin_args(
    handlers: TUICommandHandlers, mock_app: MockApp
) -> None:
    handlers._cmd_denegar([])
    assert any("Uso: /denegar" in msg for msg, _ in mock_app.notifications)


def test_cmd_denegar_ok(
    handlers: TUICommandHandlers, mock_app: MockApp
) -> None:
    handlers._cmd_denegar(["t1"])
    assert mock_app.rechazados == ["t1"]


def test_cmd_modificar_sin_args(
    handlers: TUICommandHandlers, mock_app: MockApp
) -> None:
    handlers._cmd_modificar(["t1"])
    assert any("Uso: /modificar" in msg for msg, _ in mock_app.notifications)


def test_cmd_modificar_sin_proyecto(
    handlers: TUICommandHandlers, mock_app: MockApp
) -> None:
    mock_app.active_project = None
    handlers._cmd_modificar(["t1", "feedback"])
    assert any("Selecciona un proyecto" in msg for msg, _ in mock_app.notifications)


def test_cmd_modificar_ok(
    handlers: TUICommandHandlers,
    mock_app: MockApp,
    fake_artifact_service: Any,
) -> None:
    handlers._cmd_modificar(["t1", "más", "diálogo"])
    assert any("Feedback guardado" in msg for msg, _ in mock_app.notifications)
    assert mock_app.focused_text == "/redactar "


def test_cmd_revert_sin_args(
    handlers: TUICommandHandlers, mock_app: MockApp
) -> None:
    handlers._cmd_revert([])
    assert any("Uso: /revert" in msg for msg, _ in mock_app.notifications)


def test_cmd_revert_sin_proyecto(
    handlers: TUICommandHandlers, mock_app: MockApp
) -> None:
    mock_app.active_project = None
    handlers._cmd_revert(["t1"])
    assert any("Selecciona un proyecto" in msg for msg, _ in mock_app.notifications)


def test_cmd_revert_ok(
    handlers: TUICommandHandlers,
    mock_app: MockApp,
    fake_artifact_service: Any,
) -> None:
    handlers._cmd_revert(["t1"])
    assert any("Revertido" in msg for msg, _ in mock_app.notifications)


def test_cmd_revert_error(
    handlers: TUICommandHandlers,
    mock_app: MockApp,
    monkeypatch: Any,
) -> None:
    class Boom:
        def __init__(self, _proyecto: str) -> None:
            pass

        def revertir(self, _task_id: str) -> Path:
            raise RuntimeError("boom")

    monkeypatch.setattr(ch, "ArtifactService", Boom)
    handlers._cmd_revert(["t1"])
    assert any("No se pudo revertir" in msg for msg, _ in mock_app.notifications)


def test_cmd_plan_sin_proyecto(
    handlers: TUICommandHandlers, mock_app: MockApp
) -> None:
    mock_app.active_project = None
    handlers._cmd_plan([])
    assert any("Selecciona un proyecto" in msg for msg, _ in mock_app.notifications)


def test_cmd_plan_ok(
    handlers: TUICommandHandlers,
    mock_app: MockApp,
    fake_paths: Any,
) -> None:
    base = fake_paths.ruta_proyecto("demo") / "arcos" / "001_arco" / "capitulos"
    (base / "001_cap").mkdir(parents=True)
    (base / "002_cap").mkdir(parents=True)
    handlers._cmd_plan(["desc"])
    assert mock_app.state_machine.es(FlightMode.PLANNING)
    assert len(mock_app.task_registry.listar()) == 2
    assert mock_app.todo_list_mostrada is True


def test_cmd_auto_ya_activo(
    handlers: TUICommandHandlers, mock_app: MockApp
) -> None:
    mock_app.state_machine.transicionar(FlightMode.AUTO_RUNNING)
    handlers._cmd_auto([])
    assert any("ya está activo" in msg for msg, _ in mock_app.notifications)


def test_cmd_auto_sin_proyecto(
    handlers: TUICommandHandlers, mock_app: MockApp
) -> None:
    mock_app.active_project = None
    handlers._cmd_auto([])
    assert any("Selecciona un proyecto" in msg for msg, _ in mock_app.notifications)


@pytest.mark.asyncio
async def test_cmd_auto_ok(
    handlers: TUICommandHandlers,
    mock_app: MockApp,
    capture_tasks: None,
) -> None:
    handlers._cmd_auto([])
    await _run_tasks(mock_app)
    assert mock_app.state_machine.es(FlightMode.AUTO_RUNNING)
    assert mock_app.ejecutar_tareas_auto is True


def test_cmd_stop(
    handlers: TUICommandHandlers, mock_app: MockApp
) -> None:
    class Worker:
        detenido = False

        def detener(self) -> None:
            self.detenido = True

    mock_app._autopilot_worker = Worker()
    mock_app.state_machine.transicionar(FlightMode.AUTO_RUNNING)
    handlers._cmd_stop([])
    assert mock_app._autopilot_worker.detenido is True
    assert mock_app.state_machine.es(FlightMode.AUTO_HALTED)


# ── Dashboard y métricas ──────────────────────────────────────────────


def test_cmd_status_sin_proyecto(
    handlers: TUICommandHandlers, mock_app: MockApp
) -> None:
    mock_app.active_project = None
    handlers._cmd_status([])
    assert any("Selecciona un proyecto" in msg for msg, _ in mock_app.notifications)


def test_cmd_status_ok(
    handlers: TUICommandHandlers,
    mock_app: MockApp,
    fake_dashboard_service: Any,
) -> None:
    handlers._cmd_status([])
    assert "Estado del proyecto" in mock_app.visor_text
    assert "explorador" in mock_app.tabs


def test_cmd_status_error(
    handlers: TUICommandHandlers,
    mock_app: MockApp,
    monkeypatch: Any,
) -> None:
    class Boom:
        def __init__(self, _proyecto: str, task_registry: Any | None = None) -> None:
            pass

        def estado_proyecto(self) -> dict[str, Any]:
            raise RuntimeError("boom")

    monkeypatch.setattr(ch, "DashboardService", Boom)
    handlers._cmd_status([])
    assert any("No se pudo generar el estado" in msg for msg, _ in mock_app.notifications)


def test_cmd_costes_sin_proyecto(
    handlers: TUICommandHandlers, mock_app: MockApp
) -> None:
    mock_app.active_project = None
    handlers._cmd_costes([])
    assert any("Selecciona un proyecto" in msg for msg, _ in mock_app.notifications)


def test_cmd_costes_ok(
    handlers: TUICommandHandlers,
    mock_app: MockApp,
    fake_dashboard_service: Any,
) -> None:
    handlers._cmd_costes([])
    assert "Costes de producción" in mock_app.visor_text
    assert "$0.5000" in mock_app.visor_text
    assert "$10.00" in mock_app.visor_text


def test_cmd_costes_error(
    handlers: TUICommandHandlers,
    mock_app: MockApp,
    monkeypatch: Any,
) -> None:
    class Boom:
        def __init__(self, _proyecto: str) -> None:
            pass

        def resumen_costes(self) -> CostSnapshot:
            raise RuntimeError("boom")

    monkeypatch.setattr(ch, "DashboardService", Boom)
    handlers._cmd_costes([])
    assert any("No se pudieron cargar costes" in msg for msg, _ in mock_app.notifications)


def test_cmd_dashboard_sin_proyecto(
    handlers: TUICommandHandlers, mock_app: MockApp
) -> None:
    mock_app.active_project = None
    handlers._cmd_dashboard([])
    assert any("Selecciona un proyecto" in msg for msg, _ in mock_app.notifications)


def test_cmd_dashboard_abre(
    handlers: TUICommandHandlers,
    mock_app: MockApp,
    fake_dashboard_screen: Any,
) -> None:
    handlers._cmd_dashboard([])
    assert len(mock_app.screens) == 1
    screen, _ = mock_app.screens[0]
    assert isinstance(screen, fake_dashboard_screen)
    assert screen.proyecto == "demo"


# ── Utilidades y demos ────────────────────────────────────────────────


def test_cmd_info(handlers: TUICommandHandlers, mock_app: MockApp) -> None:
    handlers._cmd_info([])
    assert "MORGENSTERN FACTORÍA" in mock_app.visor_text
    assert "explorador" in mock_app.tabs


@pytest.mark.asyncio
async def test_cmd_prueba_ok(
    handlers: TUICommandHandlers,
    mock_app: MockApp,
    fake_demo_tester: Any,
    capture_tasks: None,
) -> None:
    handlers._cmd_prueba([])
    await _run_tasks(mock_app)
    assert any("superada" in msg for msg in mock_app.logs)
    assert any("Prueba de Kimi" in msg for msg, _ in mock_app.notifications)


@pytest.mark.asyncio
async def test_cmd_prueba_fallo(
    handlers: TUICommandHandlers,
    mock_app: MockApp,
    monkeypatch: Any,
    capture_tasks: None,
) -> None:
    from herramientas.services import demo_tester as dt

    async def _ko(on_log_fn: Any | None = None) -> tuple[bool, str]:
        return False, "fallo"

    monkeypatch.setattr(dt, "ejecutar_demo_completo", _ko)
    handlers._cmd_prueba([])
    await _run_tasks(mock_app)
    assert any("Fallo en la prueba" in msg for msg in mock_app.logs)
    assert any("Prueba fallida" in msg for msg, _ in mock_app.notifications)
