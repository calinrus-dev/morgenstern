"""
MORGENSTERN — Terminal User Interface (TUI)

Centro de control interactivo basado en Textual. Permite explorar proyectos,
leer y auditar capítulos, consultar fichas de personajes, chatear con los
agentes y ejecutar los pipelines del motor sin salir de la terminal.

Diseño robusto:
  - Lazy loading en el explorador para no bloquear la UI con grandes árboles.
  - Chat persistente por capítulo en .agentes/sesion_chat.json.
  - Validación del contexto activo antes de ejecutar comandos de pipeline.
"""

from __future__ import annotations

import asyncio
import logging
import os
import time
from collections.abc import Coroutine
from pathlib import Path
from typing import Any, cast

from dotenv import load_dotenv
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal
from textual.reactive import reactive
from textual.widgets import (
    Footer,
    Header,
    Input,
    Markdown,
    ProgressBar,
    RichLog,
    Static,
    TabbedContent,
    TabPane,
)

from herramientas import config, setup_assistant, tui_services
from herramientas import paths as paths_mod
from herramientas.api_client import LLMClient, crear_cliente_llm
from herramientas.services import (
    ArtifactService,
    AutopilotHaltedError,
    AutopilotWorker,
    FlightMode,
    NotificationService,
    SlashCommandDispatcher,
    StateMachine,
    TaskRegistry,
    ToolRegistry,
)
from herramientas.services.budget_guard import BudgetExceededError
from herramientas.services.context_shield import ContextShield
from herramientas.services.git_checkpoint import GitCheckpointError, GitCheckpointService
from herramientas.services.models import Artifact, Task
from herramientas.tui.action_handlers import ActionHandlers
from herramientas.tui.chat_manager import ChatManager
from herramientas.tui.command_handlers import TUICommandHandlers
from herramientas.tui.command_provider import MorgenCommandProvider
from herramientas.tui.explorer_manager import ExplorerManager
from herramientas.tui.screens.onboarding import OnboardingScreen
from herramientas.tui.screens.setup_screen import SetupScreen
from herramientas.tui.screens.splash import SplashScreen
from herramientas.tui.widgets.artifact_card import ArtifactCard
from herramientas.tui.widgets.chat_panel import ChatPanel
from herramientas.tui.widgets.console_panel import ConsolePanel
from herramientas.tui.widgets.explorer_panel import ExplorerPanel, NodeSelected
from herramientas.tui.widgets.node_data import NodeData
from herramientas.tui.widgets.todo_list import TodoList
from herramientas.tui.widgets.warning_panel import WarningPanel

load_dotenv()

logger = logging.getLogger("morgenstern.tui")

def _listar_proyectos() -> list[Path]:
    """Devuelve los directorios de proyecto ordenados."""
    if not paths_mod.PROYECTOS_DIR.exists():
        return []
    return sorted(p for p in paths_mod.PROYECTOS_DIR.iterdir() if p.is_dir())


class MorgensternTUI(App[None]):
    """Aplicación Textual principal de MORGENSTERN."""

    TITLE = "MORGENSTERN v13.0"
    SUB_TITLE = "Factoría literaria · TUI"
    COMMANDS = App.COMMANDS | {MorgenCommandProvider}
    CSS = """
    Screen {
        layout: vertical;
        background: $surface-darken-1;
    }
    Header {
        background: $primary;
        color: $text;
        text-style: bold;
        border-bottom: heavy $accent;
    }
    Footer {
        background: $surface;
        color: $text-muted;
        border-top: hkey $primary;
    }
    TabbedContent {
        border: round $primary-darken-1;
        background: $surface-darken-1;
    }
    TabbedContent:focus {
        border: round $accent;
    }
    Tabs {
        background: $surface;
    }
    Tab {
        background: $surface;
        color: $text-muted;
    }
    Tab:focus {
        color: $text;
        text-style: bold;
        background: $primary-darken-2;
    }
    Tab.-active {
        color: $text;
        text-style: bold underline;
        background: $primary-darken-2;
    }
    #warning-panel {
        dock: right;
        width: 22%;
        height: 100%;
        border: round $warning;
        background: $surface;
        padding: 0 1;
    }
    #warning-title {
        text-style: bold;
        color: $warning;
        text-align: center;
        padding: 1 0;
    }
    #explorador {
        width: 35%;
        height: 100%;
        border: round $primary;
        background: $surface;
        padding: 0 1;
    }
    #explorador-arbol {
        width: 100%;
        height: 100%;
        border: none;
    }
    #visor {
        width: 65%;
        height: 100%;
        border: round $accent;
        background: $surface;
        padding: 1 2;
    }
    #command-input {
        dock: bottom;
        height: 3;
        border: tall $accent;
        background: $surface;
        margin: 0 1;
    }
    #command-input:focus {
        border: tall $success;
    }
    #chat-panel {
        border: round $success-darken-2;
        background: $surface;
    }
    #chat-input {
        border: tall $success;
        background: $surface;
        margin: 0 1;
    }
    #chat-input:focus {
        border: tall $warning;
    }
    #consola-panel {
        border: round $primary-darken-2;
        background: $surface;
    }
    #status-bar {
        height: 1;
        background: $primary-darken-2;
        color: $text;
        padding: 0 1;
        text-style: bold;
        border-bottom: hkey $accent;
    }
    #progress-bar {
        height: 1;
        visibility: hidden;
    }
    #progress-bar.visible {
        visibility: visible;
    }
    Static.bienvenida-titulo {
        text-style: bold underline;
        color: $accent;
    }
    Static.bienvenida-sub {
        color: $text-muted;
    }
    Tree > .tree--cursor {
        background: $accent 40%;
    }
    Tree > .tree--highlight {
        background: $primary 30%;
    }
    .pensamiento-acordeon {
        border: round $warning-darken-2;
        background: $surface-darken-1;
        margin: 0 1 1 1;
    }
    .pensamiento-contenido {
        color: $text-muted;
        text-style: italic;
    }
    """
    ENABLE_COMMAND_PALETTE = True

    BINDINGS = [
        Binding("q", "quit", "Salir"),
        Binding("1", "tab('explorador')", "Explorador"),
        Binding("2", "tab('consola')", "Consola"),
        Binding("3", "tab('chat')", "Chat"),
        Binding("slash", "command_palette", "Comandos"),
        Binding("r", "redactar", "Redactar"),
        Binding("a", "auditar", "Auditar"),
        Binding("b", "compilar", "Compilar"),
        Binding("v", "validar", "Validar"),
        Binding("i", "inyectar", "Inyectar"),
        Binding("e", "exportar", "Exportar"),
    ]

    active_project: reactive[str | None] = reactive(None)
    active_node: reactive[NodeData | None] = reactive(None)

    def __init__(
        self,
        *,
        mostrar_onboarding: bool = True,
        mostrar_splash: bool = True,
        mostrar_setup: bool = True,
        llm_provider: str | None = None,
        **kwargs: Any,
    ):
        super().__init__(**kwargs)
        self.chat_history: list[dict[str, Any]] = []
        self.chat_session: str = "default"
        self.llm_client: LLMClient | None = None
        self._llm_provider = llm_provider
        self._progress_task: asyncio.Task[None] | None = None
        self._mostrar_onboarding = mostrar_onboarding
        self._mostrar_splash = mostrar_splash
        self._mostrar_setup = mostrar_setup
        self._state_machine_proyecto: str | None = None
        self.state_machine = StateMachine(FlightMode.MANUAL)
        self.task_registry = TaskRegistry()
        self._autopilot_worker: AutopilotWorker | None = None
        self._proyectos_checkpoint_inicial: set[str] = set()
        self._handlers = TUICommandHandlers(self)
        self.action_handlers = ActionHandlers(self)
        self.chat_manager = ChatManager(self)
        self.explorer_manager = ExplorerManager(self)
        self._slash = SlashCommandDispatcher(self._handlers)

    def __getattr__(self, name: str) -> Any:
        """Delega dinámicamente las acciones Textual a ActionHandlers."""
        if name.startswith("action_"):
            handlers = self.__dict__.get("action_handlers")
            if handlers is not None:
                handler = getattr(handlers, name, None)
                if handler is not None:
                    return handler
        raise AttributeError(f"'{type(self).__name__}' object has no attribute '{name}'")

    def compose(self) -> ComposeResult:
        yield Header()
        yield Static(
            "Proyecto: ninguno | Nodo: ninguno",
            id="status-bar",
        )
        yield WarningPanel(id="warning-panel")
        with TabbedContent(initial="explorador-tab"):
            with TabPane("Explorador", id="explorador-tab"), Horizontal(id="explorador-layout"):  # noqa: SIM117
                yield ExplorerPanel(id="explorador")
                yield Markdown(
                    "```\n"
                    "╔════════════════════════════════════════════════════════════╗\n"
                    "║                                                            ║\n"
                    "║   ███╗   ███╗ ██████╗ ██████╗  ██████╗ ███████╗███╗   ██╗  ║\n"
                    "║   ████╗ ████║██╔═══██╗██╔══██╗██╔════╝ ██╔════╝████╗  ██║  ║\n"
                    "║   ██╔████╔██║██║   ██║██████╔║██║  ███╗█████╗  ██╔██╗ ██║  ║\n"
                    "║   ██║╚██╔╝██║██║   ██║██╔══██╗██║   ██║██╔══╝  ██║╚██╗██║  ║\n"
                    "║   ██║ ╚═╝ ██║╚██████╔╝██║  ██║╚██████╔╝███████╗██║ ╚████║  ║\n"
                    "║   ╚═╝     ╚═╝ ╚═════╝ ╚═╝  ╚═╝ ╚═════╝ ╚══════╝╚═╝  ╚═══╝  ║\n"
                    "║                                                            ║\n"
                    "║              F A C T O R Í A   L I T E R A R I A           ║\n"
                    "║                      v e r s i ó n  1 3 . 0                ║\n"
                    "╚════════════════════════════════════════════════════════════╝\n"
                    "```\n\n"
                    "Bienvenido a la **factoría literaria automatizada**.\n\n"
                    "- Selecciona un proyecto en el **explorador** (izquierda).\n"
                    "- Abre un capítulo para leerlo o escribir.\n"
                    "- Escribe cualquier mensaje para hablar con el agente.\n"
                    "- Pulsa **`/`** para abrir la **paleta de comandos**.\n\n"
                    "**Atajos:** `1` Explorador · `2` Consola · `3` Chat · "
                    "`/` Paleta · `q` Salir",
                    id="visor",
                )
            with TabPane("Consola", id="consola-tab"):
                yield ConsolePanel(id="consola-panel")
            with TabPane("Chat del Agente", id="chat-tab"):
                yield ChatPanel(id="chat-panel")
        yield Input(placeholder="Comando /help para ayuda...", id="command-input")
        yield Footer()

    def on_mount(self) -> None:
        if self._mostrar_splash:
            self.push_screen(SplashScreen(), callback=self._post_splash)
        else:
            self._post_splash()

    def _post_splash(self, _result: None = None) -> None:
        if self._mostrar_setup and not setup_assistant.es_configuracion_minima_valida():
            self.push_screen(
                SetupScreen(root_dir=paths_mod.ROOT_DIR),
                callback=self._on_setup_complete,
            )
            return
        self._continuar_arranque()

    def _on_setup_complete(self, valores: dict[str, str] | None) -> None:
        """Escribe .env y recarga servicios tras el modal de configuracion."""
        if valores:
            env_path = paths_mod.ROOT_DIR / ".env"
            setup_assistant.escribir_env(env_path, valores)
            setup_assistant.aplicar_a_entorno(valores)
            self.notify("Configuracion guardada", title="Setup", timeout=4)
        self._continuar_arranque()

    def _continuar_arranque(self) -> None:
        """Flujo comun de arranque tras splash/setup."""
        self.explorer_manager._cargar_explorador()
        self.notify(
            "MORGENSTERN v13.0 listo. Usa /help para ver comandos.",
            title="Bienvenido",
            timeout=4,
        )
        self.chat_manager._chat(
            "system", "Agente literario listo. Selecciona un proyecto y hazme una pregunta."
        )
        try:
            self.llm_client = crear_cliente_llm(self._llm_provider or os.getenv("LLM_PROVIDER"))
            self._context_shield = ContextShield(
                modelo=getattr(self.llm_client, "model", None),
                llm_client=self.llm_client,
            )
        except Exception as exc:
            self.notify(
                f"No se pudo inicializar el cliente LLM: {exc}",
                title="LLM",
                severity="warning",
                timeout=6,
            )
            self._context_shield = ContextShield()
        if self._mostrar_onboarding and not _listar_proyectos():
            self.push_screen(OnboardingScreen())

    def _asegurar_checkpoint_inicial(self, proyecto: str) -> None:
        """Inicializa el repo Git del proyecto y crea un checkpoint inicial."""
        if proyecto in self._proyectos_checkpoint_inicial:
            return
        self._proyectos_checkpoint_inicial.add(proyecto)
        try:
            servicio = GitCheckpointService(proyecto)
            servicio.asegurar_repo()
            servicio.checkpoint("checkpoint inicial de la sesión TUI")
        except GitCheckpointError as exc:
            self._log(f"[yellow]No se pudo crear checkpoint inicial: {exc}[/yellow]")

    def watch_active_project(self, proyecto: str | None) -> None:
        """Recarga servicios persistentes cuando cambia el proyecto activo."""
        if proyecto == self._state_machine_proyecto:
            return
        self._state_machine_proyecto = proyecto
        if proyecto:
            self.state_machine = StateMachine(FlightMode.MANUAL, proyecto=proyecto)
            self.task_registry = TaskRegistry(proyecto=proyecto)
            self.task_registry.cargar()
            self._asegurar_checkpoint_inicial(proyecto)
        else:
            self.state_machine = StateMachine(FlightMode.MANUAL)
            self.task_registry = TaskRegistry()

    # ── Explorador con lazy loading ──────────────────────────
    def on_node_selected(self, event: NodeSelected) -> None:
        """Recibe la selección de un nodo del explorador."""
        data = event.data
        self.active_node = data
        if data.proyecto:
            self.active_project = data.proyecto
        self._actualizar_status_bar()
        self.chat_manager._cargar_chat_activo()
        self._actualizar_panel_advertencias()
        if data.tipo in {"archivo", "version"} and data.ruta:
            self._mostrar_archivo(data.ruta)
        elif data.tipo == "capitulo" and data.ruta:
            self._mostrar_archivo(data.ruta / "borrador.md")
        elif data.tipo == "personaje" and data.ruta:
            ficha = data.ruta / "ficha.md"
            if ficha.exists():
                self._mostrar_archivo(ficha)

    def _actualizar_panel_advertencias(self) -> None:
        """Recarga el panel de advertencias con fallos canónicos del nodo activo."""
        panel = self.query_one("#warning-panel", WarningPanel)
        advertencias: list[str] = []
        try:
            from herramientas.services.canon_guard import CanonGuard, CanonIndex

            if not self.active_project:
                panel.actualizar([])
                return
            indice = CanonIndex(self.active_project)
            guard = CanonGuard(indice)
            texto = ""
            if self.active_node and self.active_node.ruta:
                if self.active_node.tipo == "capitulo":
                    borrador = self.active_node.ruta / "borrador.md"
                    if borrador.exists():
                        texto = borrador.read_text(encoding="utf-8")
                elif self.active_node.tipo in {"archivo", "version"}:
                    if self.active_node.ruta.exists():
                        texto = self.active_node.ruta.read_text(encoding="utf-8")
            if texto:
                reporte = guard.auditar(texto)
                advertencias = [
                    f"[{f.gravedad}] {f.tipo}: {f.descripcion}" for f in reporte.fallos
                ]
        except Exception as exc:
            advertencias = [f"No se pudo auditar: {exc}"]
        panel.actualizar(advertencias)

    def _mostrar_archivo(self, ruta: Path) -> None:
        visor = self.query_one("#visor", Markdown)
        if not ruta.exists():
            visor.update(f"# Error\n\nNo se encuentra: {ruta}")
            return
        contenido = ruta.read_text(encoding="utf-8")
        visor.update(contenido)
        self._log(f"Abierto: {ruta}")

    # ── Consola y logs ───────────────────────────────────────
    def _log(self, mensaje: str) -> None:  # type: ignore[override]
        log = self.query_one("#consola", RichLog)
        log.write(f"[{time.strftime('%H:%M:%S')}] {mensaje}")

    # ── Barra de estado ──────────────────────────────────────
    def _actualizar_status_bar(self) -> None:
        barra = self.query_one("#status-bar", Static)
        proyecto = self.active_project or "ninguno"
        nodo = "ninguno"
        if self.active_node:
            partes = [
                self.active_node.tipo,
                self.active_node.arco,
                self.active_node.capitulo,
            ]
            nodo = " / ".join(p for p in partes if p)
        modo = self.state_machine.modo.name
        sesion = f" | Chat: {self.chat_session}"
        barra.update(f"[{modo}] Proyecto: {proyecto} | Nodo: {nodo}{sesion}")

    def _ruta_system_prompt(self, proyecto: str | None = None) -> Path:
        """Devuelve la ruta del system prompt v2 para un proyecto o el global."""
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

    def _cargar_system_prompt(self) -> str:
        """Carga el system prompt activo: proyecto > global > fallback."""
        if self.active_project:
            ruta_proyecto = self._ruta_system_prompt(self.active_project)
            if ruta_proyecto.exists():
                return ruta_proyecto.read_text(encoding="utf-8")
            # Fallback a v1 si v2 no existe en el proyecto.
            ruta_legacy = ruta_proyecto.with_name("agente_tui.md")
            if ruta_legacy.exists():
                return ruta_legacy.read_text(encoding="utf-8")
        ruta_global = self._ruta_system_prompt()
        if ruta_global.exists():
            return ruta_global.read_text(encoding="utf-8")
        ruta_legacy_global = ruta_global.with_name("agente_tui.md")
        if ruta_legacy_global.exists():
            return ruta_legacy_global.read_text(encoding="utf-8")
        return (
            "Eres un asistente experto en la factoría MORGENSTERN. "
            "Responde en español, de forma concisa y útil."
        )

    # ── Comandos ─────────────────────────────────────────────
    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id == "command-input":
            texto = event.value.strip()
            event.input.value = ""
            if texto:
                self._procesar_comando(texto)
        elif event.input.id == "chat-input":
            from herramientas.tui.widgets.chat_panel import ChatInput

            chat_input = cast(ChatInput, event.input)
            real_val = getattr(chat_input, "real_value", event.value)
            texto = real_val.strip()
            if hasattr(chat_input, "pasted_text"):
                chat_input.pasted_text = None
                chat_input.placeholder_text = None
            if hasattr(chat_input, "attached_file_path"):
                chat_input.attached_file_path = None
                chat_input.attached_file_content = None
                chat_input.attached_placeholder = None
            chat_input.value = ""
            if texto:
                asyncio.create_task(self.chat_manager._enviar_chat(texto))

    def _procesar_comando(self, comando: str) -> None:
        if not comando.startswith("/"):
            # Fallback conversacional: cualquier texto sin / va al agente.
            asyncio.create_task(self.chat_manager._enviar_chat(comando))
            return
        self._slash.dispatch(comando)

    def _mostrar_todo_list(self) -> None:
        tabs = self.query_one(TabbedContent)
        tabs.active = "chat-tab"
        chat_log = self.query_one("#chat-log", RichLog)
        chat_log.write("[bold green]Agente:[/bold green] Lista de tareas:")
        chat_log.write(TodoList(self.task_registry.listar()))

    def _aprobar_tarea(self, task_id: str) -> None:
        try:
            self.task_registry.aprobar(task_id)
            self._log(f"Tarea {task_id} aprobada.")
            self._mostrar_todo_list()
            self._actualizar_status_bar()
        except Exception as exc:
            self.notify(f"Error aprobando tarea: {exc}", severity="error")

    def _rechazar_tarea(self, task_id: str) -> None:
        try:
            self.task_registry.rechazar(task_id)
            self._log(f"Tarea {task_id} rechazada.")
            self._mostrar_todo_list()
        except Exception as exc:
            self.notify(f"Error rechazando tarea: {exc}", severity="error")

    async def _ejecutar_tarea_manual(self, task_id: str) -> None:
        try:
            tarea = self.task_registry.tareas[task_id]
            await self._ejecutar_tarea(tarea)
            self.task_registry.marcar_completada(task_id)
            self._mostrar_todo_list()
        except Exception as exc:
            self.notify(f"Error ejecutando tarea: {exc}", severity="error")

    async def _ejecutar_tareas_auto(self) -> None:
        proyecto = self.active_project
        if proyecto is None:
            return

        async def _generar(tarea: Task) -> Any:
            return await tui_services.servicio_generar_borrador(
                tarea.proyecto,
                tarea.arco,
                tarea.capitulo,
                negative_constraints=tarea.negative_constraints,
                temperatura=tarea.temperatura,
            )

        self._autopilot_worker = AutopilotWorker(
            state_machine=self.state_machine,
            task_registry=self.task_registry,
            artifact_service=ArtifactService(proyecto),
            tool_registry=ToolRegistry(
                proyecto=proyecto,
                task_registry=self.task_registry,
            ),
            generar_borrador=_generar,
            max_intentos=3,
            on_log=lambda msg: self._log(msg),
            on_notify=lambda msg, title: self.notify(msg, title=title, timeout=3),
            notification_service=NotificationService(),
        )

        try:
            await self._autopilot_worker.run()
        except AutopilotHaltedError as exc:
            self._actualizar_status_bar()
            self.notify(
                f"Piloto automático abortado: {exc}",
                title="Auto",
                severity="error",
                timeout=8,
            )
        except Exception as exc:
            self.state_machine.mutar_a_auto_halted(str(exc))
            self._actualizar_status_bar()
            self.notify(
                f"CRITICAL: Piloto automático abortado. {exc}",
                title="Auto",
                severity="error",
                timeout=8,
            )
        finally:
            self._autopilot_worker = None
            self._mostrar_todo_list()

    async def _ejecutar_tarea(self, tarea: Task) -> None:
        respuesta = await tui_services.servicio_generar_borrador(
            tarea.proyecto, tarea.arco, tarea.capitulo
        )
        servicio = ArtifactService(tarea.proyecto)
        artifact = servicio.crear_artefacto(
            arco=tarea.arco,
            capitulo=tarea.capitulo,
            tipo="redaccion",
            contenido=respuesta.texto,
            coste_usd=0.0,
            tokens_in=respuesta.tokens_entrada,
            tokens_out=respuesta.tokens_salida,
        )
        servicio.aplicar(artifact.task_id)
        self.notify(f"Tarea {tarea.id} completada.", title="Auto", timeout=3)

    def _mostrar_ayuda(self) -> None:
        ayuda = """```
╔════════════════════════════════════════════════════════════════╗
║              ✦ MORGENSTERN v13.0 — AYUDA ✦                    ║
║      Escribe cualquier mensaje sin / para hablar con el agente ║
╚════════════════════════════════════════════════════════════════╝
```

---

## 🚀 Proyecto
| Comando | Descripción |
|---------|-------------|
| `/init [slug] [--nombre N]` | Crea un proyecto (interactivo sin slug) |
| `/arco <p> <slug> <título>` | Crea un arco narrativo |
| `/capitulo <p> <a> <slug> <título>` | Crea un capítulo |
| `/personaje <p> <nombre>` | Crea un personaje |
| `/find <patrón>` | Busca nodos en el explorador |

## ✏️ Edición
| Comando | Descripción |
|---------|-------------|
| `/chat <mensaje>` | Envía un mensaje al agente |
| `/stream <mensaje>` | Chat con streaming de tokens |
| `/system` | Edita el system prompt del proyecto |
| `/redactar` | Orquesta el capítulo activo |
| `/inyectar` | Aplica cambios del cliente al capítulo activo |

## 💬 Sesiones de chat
| Comando | Descripción |
|---------|-------------|
| `/chat nuevo <nombre>` | Crea una sesión de chat |
| `/chat listar` | Lista sesiones del capítulo activo |
| `/chat cargar <nombre>` | Carga una sesión de chat |
| `/chat borrar <nombre>` | Borra una sesión de chat |
| `/chat renombrar <viejo> <nuevo>` | Renombra una sesión de chat |

## 🏭 Producción
| Comando | Descripción |
|---------|-------------|
| `/auditar` | Audita el capítulo activo |
| `/validar` | Valida el capítulo activo |
| `/compilar` | Compila el proyecto activo a EPUB |
| `/audio` | Renderiza audio del proyecto activo |
| `/video` | Renderiza video del proyecto activo |
| `/exportar [alcance] [formato]` | Exporta `capitulo/arco/obra` a EPUB o Markdown |

## 📦 Artefactos y planificación
| Comando | Descripción |
|---------|-------------|
| `/artefactos` | Lista artefactos en staging |
| `/aceptar <task_id>` | Aplica un artefacto al capítulo |
| `/denegar <task_id>` | Rechaza un artefacto |
| `/modificar <task_id> <feedback>` | Guarda feedback para refinar |
| `/revert <task_id>` | Deshace una aplicación |
| `/plan [descripción]` | Activa modo planificador |
| `/auto` | Ejecuta tareas aprobadas |
| `/stop` | Detiene el piloto automático |

## 🧭 Contexto
| Comando | Descripción |
|---------|-------------|
| `/resumen` | Resumen del nodo activo |
| `/personajes` | Lista personajes del proyecto activo |
| `/mundo` | Lista archivos de mundo del proyecto activo |
| `/status` | Cuadro de mandos del proyecto activo |
| `/costes` | Tokens e iteraciones consumidas |
| `/dashboard` | Dashboard de producción y presupuesto |
| `/config` | Configuración de entorno relevante |
| `/info` | Versión y especificaciones del sistema |

## 🖥️ Consola y sesión
| Comando | Descripción |
|---------|-------------|
| `/help` | Muestra esta ayuda |
| `/info` | Versión y especificaciones del sistema |
| `/clear` | Limpia la consola |
| `/reload` | Recarga el explorador de proyectos |
| `/tema` | Alterna entre modo claro y oscuro |
| `/guardar` | Fuerza el guardado del chat activo |
| `/compactar` | Compacta manualmente la memoria del chat |
| `/limpiar_chat` | Limpia el historial visible del chat |

---

**Atajos:** `1` Explorador · `2` Consola · `3` Chat · `/` Paleta · `q` Salir · "
                    "`r/a/v/b/i/e` acciones rápidas.
"""
        self.query_one("#visor", Markdown).update(ayuda)
        self.action_handlers.action_tab("explorador")

    def _focus_command_with_text(self, texto: str) -> None:
        input_cmd = self.query_one("#command-input", Input)
        input_cmd.value = texto
        input_cmd.focus()

    def _crear_proyecto_demo(self) -> None:
        from herramientas import bricks

        try:
            ruta = bricks.init_proyecto(slug="demo", nombre="Proyecto de demostración")
            self.notify(f"Demo creado en {ruta}", title="Demo", timeout=4)
            self.call_later(self.explorer_manager._cargar_explorador)
        except Exception as exc:
            self.notify(
                f"No se pudo crear el demo: {exc}",
                title="Error",
                severity="error",
                timeout=6,
            )

    # ── Progreso visual ──────────────────────────────────────
    def _mostrar_progreso(self, visible: bool) -> None:
        barra = self.query_one("#progress-bar", ProgressBar)
        if visible:
            barra.styles.visibility = "visible"
            barra.update(progress=0)
        else:
            barra.styles.visibility = "hidden"
            barra.update(progress=100)

    async def _tarea_con_progreso(self, coro: Coroutine[Any, Any, Any]) -> None:
        self._mostrar_progreso(True)
        try:
            await coro
        except BudgetExceededError as exc:
            logger.warning("Freno de emergencia por límite de presupuesto: %s", exc)
            self._log(f"[red]🚨 Budget Guard: {exc}[/red]")
            self.notify(str(exc), title="Budget Guard", severity="error", timeout=10)
        except Exception as exc:
            logger.exception("Error en tarea de fondo")
            self._log(f"[red]Error: {exc}[/red]")
        finally:
            self._mostrar_progreso(False)

    # ── Validación de contexto activo ────────────────────────
    def _requiere_capitulo(self, accion: str) -> tuple[str, str, str] | None:
        """Valida que el nodo activo sea un capítulo válido."""
        nodo: NodeData | None = self.active_node
        if (
            nodo is None
            or nodo.proyecto is None
            or nodo.arco is None
            or nodo.capitulo is None
        ):
            self._log(
                f"[red]ERROR: Comando /{accion} denegado. "
                "Selecciona un capítulo válido en el explorador lateral.[/red]"
            )
            return None
        return nodo.proyecto, nodo.arco, nodo.capitulo

    def _requiere_proyecto(self, accion: str) -> bool:
        """Valida que haya un proyecto activo."""
        if not self.active_project:
            self._log(
                f"[red]ERROR: Comando /{accion} denegado. "
                "Selecciona un proyecto en el explorador lateral.[/red]"
            )
            return False
        return True

    # ── Acciones de pipeline ─────────────────────────────────
    async def _redactar_capitulo(self, proyecto: str, arco: str, capitulo: str) -> None:
        respuesta = await tui_services.servicio_generar_borrador(proyecto, arco, capitulo)
        servicio = ArtifactService(proyecto)
        artifact = servicio.crear_artefacto(
            arco=arco,
            capitulo=capitulo,
            tipo="redaccion",
            contenido=respuesta.texto,
            coste_usd=0.0,
            tokens_in=respuesta.tokens_entrada,
            tokens_out=respuesta.tokens_salida,
        )
        self._mostrar_artefacto(artifact)
        self.notify(
            f"Artefacto '{artifact.task_id}' en staging",
            title="Redactor",
            timeout=4,
        )

    def _mostrar_artefacto(self, artifact: Artifact) -> None:
        tabs = self.query_one(TabbedContent)
        tabs.active = "chat-tab"
        chat_log = self.query_one("#chat-log", RichLog)
        chat_log.write("[bold green]Agente:[/bold green] Generé un artefacto en staging:")
        chat_log.write(ArtifactCard(artifact))

    def _aplicar_artefacto(self, task_id: str) -> None:
        if not self.active_project:
            self.notify("Selecciona un proyecto.", severity="warning")
            return
        try:
            servicio = ArtifactService(self.active_project)
            ruta = servicio.aplicar(task_id)
            self.notify(f"Aplicado: {ruta.name}", title="Artefacto", timeout=4)
            self.call_later(self.explorer_manager._cargar_explorador)
        except Exception as exc:
            self.notify(f"No se pudo aplicar: {exc}", title="Artefacto", severity="error")

    def _rechazar_artefacto(self, task_id: str) -> None:
        if not self.active_project:
            self.notify("Selecciona un proyecto.", severity="warning")
            return
        try:
            servicio = ArtifactService(self.active_project)
            servicio.rechazar(task_id)
            self.notify(f"Artefacto '{task_id}' rechazado", title="Artefacto", timeout=4)
        except Exception as exc:
            self.notify(f"No se pudo rechazar: {exc}", title="Artefacto", severity="error")

    def _preparar_modificar_artefacto(self, task_id: str) -> None:
        self._focus_command_with_text(f"/modificar {task_id} ")

    async def _auditar_capitulo(self, proyecto: str, arco: str, capitulo: str) -> None:
        texto = await tui_services.servicio_auditar_capitulo(proyecto, arco, capitulo)
        self._log("[b]Auditoría narrativa:[/b]")
        self._log(texto)

    async def _validar_capitulo(self, proyecto: str, arco: str, capitulo: str) -> None:
        ok = tui_services.servicio_validar_capitulo(proyecto, arco, capitulo)
        color = "green" if ok else "red"
        self._log(f"[{color}]Validación {'APROBADA' if ok else 'RECHAZADA'}[/{color}]")

    async def _compilar_proyecto(self, proyecto: str) -> None:
        ruta_salida = tui_services.servicio_compilar_proyecto(proyecto)
        self.notify(f"EPUB generado: {ruta_salida.name}", title="Compilador", timeout=4)
        self._log(f"[green]EPUB generado: {ruta_salida}[/green]")

    async def _renderizar_audio(self, proyecto: str) -> None:
        self._mostrar_progreso(True)
        try:
            texto = await tui_services.servicio_renderizar_audio(proyecto)
            self.notify(texto, title="Audio", timeout=4)
            self._log(f"[green]{texto}[/green]")
        except tui_services.TUIPipelineError as exc:
            self.notify(
                f"FFmpeg / Audio falló:\n{exc}",
                title="Audio",
                severity="error",
                timeout=10,
            )
            self._log(f"[red]Audio falló: {exc}[/red]")
        except Exception as exc:
            self.notify(f"Audio falló inesperadamente: {exc}", title="Audio", severity="error")
            self._log(f"[red]Audio falló: {exc}[/red]")
        finally:
            self._mostrar_progreso(False)

    async def _renderizar_video(self, proyecto: str) -> None:
        self._mostrar_progreso(True)
        try:
            texto = await tui_services.servicio_renderizar_video(proyecto)
            self.notify(texto, title="Video", timeout=4)
            self._log(f"[green]{texto}[/green]")
        except tui_services.TUIPipelineError as exc:
            self.notify(
                f"FFmpeg / Video falló:\n{exc}",
                title="Video",
                severity="error",
                timeout=10,
            )
            self._log(f"[red]Video falló: {exc}[/red]")
        except Exception as exc:
            self.notify(f"Video falló inesperadamente: {exc}", title="Video", severity="error")
            self._log(f"[red]Video falló: {exc}[/red]")
        finally:
            self._mostrar_progreso(False)

    async def _exportar_entregables(self, proyecto: str) -> None:
        self._mostrar_progreso(True)
        try:
            resultado = await tui_services.servicio_exportar_entregables(proyecto)
            exitosos = [
                paso for paso in ("epub", "audio", "video") if resultado.get(paso, {}).get("ok")
            ]
            fallidos = [
                paso for paso in ("epub", "audio", "video") if not resultado.get(paso, {}).get("ok")
            ]

            for paso in exitosos:
                info = resultado[paso]
                if paso == "audio":
                    rutas = info.get("rutas", [])
                    self._log(f"[green]{paso.upper()} generado: {len(rutas)} archivo(s)[/green]")
                else:
                    self._log(f"[green]{paso.upper()} generado: {info.get('ruta')}[/green]")

            for paso in fallidos:
                error = resultado.get(paso, {}).get("error", "error desconocido")
                self._log(f"[red]{paso.upper()} falló: {error}[/red]")

            if not fallidos:
                self.notify(
                    "Exportación completa: EPUB + audio + vídeo listos.",
                    title="Exportar",
                    timeout=6,
                )
            else:
                self.notify(
                    f"Exportación parcial. Fallidos: {', '.join(fallidos).upper()}",
                    title="Exportar",
                    severity="warning",
                    timeout=10,
                )
        except Exception as exc:
            logger.exception("Error en exportación de entregables")
            self.notify(f"Exportación falló: {exc}", title="Exportar", severity="error", timeout=10)
            self._log(f"[red]Exportación falló: {exc}[/red]")
        finally:
            self._mostrar_progreso(False)

    async def _inyectar_cambios(self, proyecto: str, arco: str, capitulo: str) -> None:
        ruta = await tui_services.servicio_reescribir_capitulo(proyecto, arco, capitulo)
        self.notify(f"Cambios aplicados: {ruta.name}", title="Injector", timeout=4)
        self.call_later(self.explorer_manager._cargar_explorador)


def main() -> None:
    config.configurar_logging()
    app = MorgensternTUI()
    app.run()


if __name__ == "__main__":
    main()
