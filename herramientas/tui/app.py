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
import contextlib
import json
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
    Tree,
)
from textual.widgets._tree import TreeNode

from herramientas import config, setup_assistant, tui_services
from herramientas import paths as paths_mod
from herramientas.api_client import LLMClient, crear_cliente_llm
from herramientas.services import (
    ArtifactService,
    AutopilotHaltedError,
    AutopilotWorker,
    ContextRetriever,
    DashboardService,
    FlightMode,
    MemoryCompactor,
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
from herramientas.tui.command_provider import MorgenCommandProvider
from herramientas.tui.screens.dashboard import DashboardScreen
from herramientas.tui.screens.onboarding import OnboardingScreen
from herramientas.tui.screens.setup_screen import SetupScreen
from herramientas.tui.screens.splash import SplashScreen
from herramientas.tui.screens.system_prompt_screen import SystemPromptScreen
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
        self._slash = SlashCommandDispatcher(self)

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
        self._cargar_explorador()
        self.notify(
            "MORGENSTERN v13.0 listo. Usa /help para ver comandos.",
            title="Bienvenido",
            timeout=4,
        )
        self._chat("system", "Agente literario listo. Selecciona un proyecto y hazme una pregunta.")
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
    def _cargar_explorador(self) -> None:
        self.query_one("#explorador", ExplorerPanel).cargar()

    def on_node_selected(self, event: NodeSelected) -> None:
        """Recibe la selección de un nodo del explorador."""
        data = event.data
        self.active_node = data
        if data.proyecto:
            self.active_project = data.proyecto
        self._actualizar_status_bar()
        self._cargar_chat_activo()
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

    def _chat(
        self,
        rol: str,
        mensaje: str,
        *,
        timestamp: str | None = None,
        guardar: bool = True,
        pensamiento: str | None = None,
    ) -> None:
        ts = timestamp or time.strftime("%H:%M")
        entrada: dict[str, Any] = {"rol": rol, "mensaje": mensaje, "timestamp": ts}
        if pensamiento:
            entrada["pensamiento"] = pensamiento
        self.chat_history.append(entrada)
        log = self.query_one("#chat-log", RichLog)
        prefijo = f"[{ts}] "
        if rol == "user":
            log.write(f"[bold cyan]{prefijo}Tú:[/bold cyan] {mensaje}")
        elif rol == "agente":
            log.write(f"[bold green]{prefijo}Agente:[/bold green] {mensaje}")
            if pensamiento:
                self._mostrar_pensamiento_chat(pensamiento)
        else:
            log.write(f"[bold yellow]{prefijo}{rol}:[/bold yellow] {mensaje}")
        if guardar:
            self._guardar_chat_activo()

    # ── Chat persistente por capítulo ────────────────────────
    def _ruta_chat_persistente(self, sesion: str | None = None) -> Path | None:
        """Devuelve la ruta de sesión de chat para el capítulo activo."""
        nodo = self.active_node
        if not nodo or not nodo.proyecto or not nodo.arco or not nodo.capitulo:
            return None
        sesion = sesion or self.chat_session
        if sesion == "default":
            return (
                paths_mod.ROOT_DIR
                / "proyectos"
                / nodo.proyecto
                / "arcos"
                / nodo.arco
                / "capitulos"
                / nodo.capitulo
                / ".agentes"
                / "sesion_chat.json"
            )
        return (
            paths_mod.ROOT_DIR
            / "proyectos"
            / nodo.proyecto
            / "arcos"
            / nodo.arco
            / "capitulos"
            / nodo.capitulo
            / ".agentes"
            / "chats"
            / f"{sesion}.json"
        )

    def _cargar_chat_activo(self) -> None:
        """Carga el historial de chat del capítulo activo si existe."""
        self.chat_history.clear()
        self.query_one("#chat-log", RichLog).clear()
        ruta = self._ruta_chat_persistente()
        if not ruta or not ruta.exists():
            self._chat(
                "system",
                f"Sesión '{self.chat_session}' lista. Selecciona un capítulo y hazme una pregunta.",
                guardar=False,
            )
            return
        try:
            data = json.loads(ruta.read_text(encoding="utf-8"))
            if isinstance(data, list):
                for entrada in data:
                    self._chat(
                        entrada.get("rol", "system"),
                        entrada.get("mensaje", ""),
                        timestamp=entrada.get("timestamp"),
                        guardar=False,
                        pensamiento=entrada.get("pensamiento"),
                    )
        except Exception as exc:
            self._chat("system", f"No se pudo cargar el chat previo: {exc}", guardar=False)

    def _guardar_chat_activo(self) -> None:
        """Guarda el historial de chat del capítulo activo."""
        ruta = self._ruta_chat_persistente()
        if not ruta:
            return
        ruta.parent.mkdir(parents=True, exist_ok=True)
        try:
            ruta.write_text(
                json.dumps(self.chat_history, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
        except Exception as exc:
            self.notify(
                f"No se pudo guardar el chat: {exc}",
                title="Chat",
                severity="warning",
                timeout=4,
            )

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

    def _cmd_system(self, args: list[str]) -> None:
        """Abre un editor modal para el system prompt del proyecto activo."""
        del args  # No se usan, se mantiene la firma uniforme.
        proyecto = self.active_project
        ruta = self._ruta_system_prompt(proyecto)
        contenido = self._cargar_system_prompt()

        def _guardar(texto: str | None) -> None:
            if texto is None:
                return
            if not texto.strip():
                self.notify("El system prompt no puede estar vacío", severity="warning")
                return
            ruta.parent.mkdir(parents=True, exist_ok=True)
            try:
                ruta.write_text(texto, encoding="utf-8")
                destino = "proyecto" if proyecto else "global"
                self.notify(
                    f"System prompt guardado ({destino})",
                    title="System Prompt",
                    timeout=4,
                )
            except Exception as exc:
                self.notify(
                    f"No se pudo guardar el system prompt: {exc}",
                    title="System Prompt",
                    severity="error",
                    timeout=6,
                )

        self.push_screen(
            SystemPromptScreen(ruta=ruta, contenido_inicial=contenido),
            callback=_guardar,
        )

    # ── Wrappers normalizados de comandos slash ──────────────
    def _cmd_help(self, args: list[str]) -> None:
        """Muestra la ayuda formateada en el visor."""
        del args  # No se usan.
        self._mostrar_ayuda()

    def _cmd_clear(self, args: list[str]) -> None:
        """Limpia el panel de consola."""
        del args  # No se usan.
        self.query_one("#consola", RichLog).clear()

    def _cmd_redactar(self, args: list[str]) -> None:
        """Orquesta el capítulo activo."""
        del args  # No se usan.
        self.action_redactar()

    def _cmd_auditar(self, args: list[str]) -> None:
        """Audita el capítulo activo."""
        del args  # No se usan.
        self.action_auditar()

    def _cmd_compilar(self, args: list[str]) -> None:
        """Compila el proyecto activo a EPUB."""
        del args  # No se usan.
        self.action_compilar()

    def _cmd_validar(self, args: list[str]) -> None:
        """Valida el capítulo activo."""
        del args  # No se usan.
        self.action_validar()

    def _cmd_audio(self, args: list[str]) -> None:
        """Renderiza audio del proyecto activo."""
        del args  # No se usan.
        self.action_audio()

    def _cmd_video(self, args: list[str]) -> None:
        """Renderiza vídeo del proyecto activo."""
        del args  # No se usan.
        self.action_video()

    def _cmd_inyectar(self, args: list[str]) -> None:
        """Aplica cambios del cliente al capítulo activo."""
        del args  # No se usan.
        self.action_inyectar()

    def _cmd_reload(self, args: list[str]) -> None:
        """Recarga el explorador de proyectos."""
        del args  # No se usan.
        self._cargar_explorador()

    def _cmd_guardar(self, args: list[str]) -> None:
        """Fuerza el guardado del chat activo."""
        del args  # No se usan.
        self._guardar_chat_activo()
        self.notify("Chat guardado", title="Chat", timeout=3)

    def _cmd_compactar(self, args: list[str]) -> None:
        """Compacta manualmente la memoria del chat."""
        del args  # No se usan.
        asyncio.create_task(self._compactar_memoria_si_necesario())

    def _cmd_limpiar_chat(self, args: list[str]) -> None:
        """Limpia el historial visible del chat."""
        del args  # No se usan.
        self.chat_history.clear()
        self.query_one("#chat-panel", ChatPanel).query_one("#chat-log", RichLog).clear()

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
                asyncio.create_task(self._enviar_chat(texto))

    def _procesar_comando(self, comando: str) -> None:
        if not comando.startswith("/"):
            # Fallback conversacional: cualquier texto sin / va al agente.
            asyncio.create_task(self._enviar_chat(comando))
            return
        self._slash.dispatch(comando)

    def _cmd_prueba(self, args: list[str]) -> None:
        del args  # No se usan.
        async def run_prueba() -> None:
            self._log("[bold yellow]Iniciando demo de integración con Kimi...[/bold yellow]")
            from herramientas.services.demo_tester import ejecutar_demo_completo
            exito, mensaje = await ejecutar_demo_completo(on_log_fn=self._log)
            if exito:
                self._log(f"[bold green]Prueba superada con éxito: {mensaje}[/bold green]")
                self.notify(
                    "Prueba de Kimi completada con éxito",
                    title="Prueba",
                    severity="information",
                )
            else:
                self._log(f"[bold red]Fallo en la prueba: {mensaje}[/bold red]")
                self.notify(f"Prueba fallida: {mensaje}", title="Prueba", severity="error")
        asyncio.create_task(run_prueba())

    def _cmd_sesiones(self, args: list[str]) -> None:
        del args  # No se usan.
        if not self._requiere_cap_chat():
            return
        from herramientas.tui.screens.session_select import SessionSelectScreen

        def _cargar_seleccionada(nombre_sesion: str | None) -> None:
            if nombre_sesion:
                self.chat_session = nombre_sesion
                self._cargar_chat_activo()
                self._actualizar_status_bar()
                self.notify(f"Sesión '{nombre_sesion}' cargada", title="Chat", timeout=4)

        self.push_screen(SessionSelectScreen(app_instance=self), callback=_cargar_seleccionada)

    def _cmd_adjuntar(self, args: list[str]) -> None:
        del args  # No se usan.
        async def run_adjuntar() -> None:
            chat_input = self.query_one("#chat-input")
            if hasattr(chat_input, "adjuntar_archivo"):
                await chat_input.adjuntar_archivo()
        asyncio.create_task(run_adjuntar())

    def _cmd_find(self, args: list[str]) -> None:
        if not args:
            self.notify("Uso: /find <patrón>", title="Buscar", severity="warning")
            return
        patron = " ".join(args).lower()
        panel = self.query_one("#explorador", ExplorerPanel)
        tree = panel.query_one(Tree)
        for nodo in self._walk_tree(tree.root):
            if patron in ExplorerPanel._label_str(nodo).lower():
                nodo.expand()
                tree.select_node(nodo)
                self.action_tab("explorador")
                return
        self.notify(f"No se encontró '{patron}'", title="Buscar", severity="warning")

    @staticmethod
    def _walk_tree(nodo: TreeNode) -> list[TreeNode]:
        """Recorre todos los nodos del árbol de forma recursiva."""
        resultado = [nodo]
        for hijo in nodo.children:
            resultado.extend(MorgensternTUI._walk_tree(hijo))
        return resultado

    def _cmd_chat(self, args: list[str]) -> None:
        if not args:
            self.notify(
                "Uso: /chat <mensaje> o /chat listar/nuevo/cargar/borrar/renombrar",
                title="Chat",
                severity="warning",
            )
            return
        sub = args[0].lower()
        if sub in {"nuevo", "listar", "cargar", "borrar", "renombrar"}:
            getattr(self, f"_chat_{sub}")(args[1:])
        else:
            asyncio.create_task(self._enviar_chat(" ".join(args)))

    def _cmd_stream(self, args: list[str]) -> None:
        if not args:
            self.notify("Uso: /stream <mensaje>", title="Stream", severity="warning")
            return
        asyncio.create_task(self._enviar_chat_stream(" ".join(args)))

    def _requiere_cap_chat(self) -> bool:
        if not self.active_node or not self.active_node.capitulo:
            self.notify(
                "Selecciona un capítulo para gestionar sesiones de chat.",
                title="Chat",
                severity="warning",
            )
            return False
        return True

    def _chat_nuevo(self, args: list[str]) -> None:
        if not args or not self._requiere_cap_chat():
            return
        nombre = args[0]
        self.chat_session = nombre
        self.chat_history.clear()
        self.query_one("#chat-log", RichLog).clear()
        self._chat("system", f"Sesión '{nombre}' iniciada.", guardar=True)
        self._actualizar_status_bar()
        self.notify(f"Sesión de chat '{nombre}' creada", title="Chat", timeout=4)

    def _chat_listar(self, args: list[str]) -> None:
        if not self._requiere_cap_chat():
            return
        ruta_default = self._ruta_chat_persistente("default")
        ruta_dummy = self._ruta_chat_persistente("dummy")
        if not ruta_default or not ruta_dummy:
            return
        ruta_dir = ruta_dummy.parent
        sesiones: list[str] = []
        if ruta_default.exists():
            sesiones.append("default")
        if ruta_dir.exists():
            sesiones.extend(sorted(p.stem for p in ruta_dir.glob("*.json")))
        if not sesiones:
            self._log("[yellow]No hay sesiones de chat guardadas.[/yellow]")
            return
        self._log(f"[b]Sesiones de chat:[/b] {', '.join(sesiones)}")

    def _chat_cargar(self, args: list[str]) -> None:
        if not args or not self._requiere_cap_chat():
            return
        self.chat_session = args[0]
        self._cargar_chat_activo()
        self._actualizar_status_bar()
        self.notify(f"Sesión '{self.chat_session}' cargada", title="Chat", timeout=4)

    def _chat_borrar(self, args: list[str]) -> None:
        if not args or not self._requiere_cap_chat():
            return
        nombre = args[0]
        ruta = self._ruta_chat_persistente(nombre)
        if ruta and ruta.exists():
            ruta.unlink()
            self.notify(f"Sesión '{nombre}' eliminada", title="Chat", timeout=4)
            if self.chat_session == nombre:
                self.chat_session = "default"
                self._cargar_chat_activo()
                self._actualizar_status_bar()
        else:
            self.notify(f"No existe la sesión '{nombre}'", title="Chat", severity="warning")

    def _chat_renombrar(self, args: list[str]) -> None:
        if len(args) < 2 or not self._requiere_cap_chat():
            return
        viejo, nuevo = args[0], args[1]
        ruta_vieja = self._ruta_chat_persistente(viejo)
        ruta_nueva = self._ruta_chat_persistente(nuevo)
        if not ruta_vieja or not ruta_vieja.exists() or not ruta_nueva:
            self.notify(f"No existe la sesión '{viejo}'", title="Chat", severity="warning")
            return
        ruta_nueva.parent.mkdir(parents=True, exist_ok=True)
        ruta_vieja.rename(ruta_nueva)
        if self.chat_session == viejo:
            self.chat_session = nuevo
            self._actualizar_status_bar()
        self.notify(f"Sesión renombrada a '{nuevo}'", title="Chat", timeout=4)

    def _cmd_resumen(self, args: list[str]) -> None:
        del args  # No se usan.
        nodo = self.active_node
        if not nodo or not nodo.proyecto:
            self.notify("Selecciona un proyecto, arco o capítulo.", severity="warning")
            return
        base = paths_mod.ROOT_DIR / "proyectos" / nodo.proyecto
        if nodo.capitulo and nodo.arco:
            ruta = base / "arcos" / nodo.arco / "capitulos" / nodo.capitulo / "resumen_capitulo.md"
        elif nodo.arco:
            ruta = base / "arcos" / nodo.arco / "resumen_arco.md"
        else:
            ruta = base / "config_proyecto.md"
        self._mostrar_archivo(ruta)
        self.action_tab("explorador")

    def _cmd_personajes(self, args: list[str]) -> None:
        del args  # No se usan.
        if not self.active_project:
            self.notify("Selecciona un proyecto.", severity="warning")
            return
        ruta = paths_mod.ROOT_DIR / "proyectos" / self.active_project / "personajes"
        if not ruta.exists():
            self._log("[yellow]No hay carpeta de personajes.[/yellow]")
            return
        nombres = sorted(p.name for p in ruta.iterdir() if p.is_dir())
        texto = "# Personajes\n\n" + (
            "\n".join(f"- {n}" for n in nombres) if nombres else "_Sin personajes_"
        )
        self.query_one("#visor", Markdown).update(texto)
        self.action_tab("explorador")

    def _cmd_mundo(self, args: list[str]) -> None:
        del args  # No se usan.
        if not self.active_project:
            self.notify("Selecciona un proyecto.", severity="warning")
            return
        ruta = paths_mod.ROOT_DIR / "proyectos" / self.active_project / "mundo"
        if not ruta.exists():
            self._log("[yellow]No hay carpeta de mundo.[/yellow]")
            return
        archivos = sorted(ruta.rglob("*.md"))
        lineas = ["# Mundo y Configuración\n"]
        for archivo in archivos:
            rel = archivo.relative_to(ruta)
            lineas.append(f"- {rel}")
        self.query_one("#visor", Markdown).update("\n".join(lineas))
        self.action_tab("explorador")

    def _cmd_config(self, args: list[str]) -> None:
        del args  # No se usan.
        vars_relevantes = [
            "LLM_PROVIDER",
            "LLM_MODEL",
            "LLM_TEMPERATURE",
            "LLM_MAX_TOKENS",
            "CONTEXT_TOKEN_BUDGET",
            "MORGENSTERN_ROOT",
            "LLM_LOCAL_FALLBACK_ENABLED",
            "LLM_FALLBACK_PROVIDER",
            "MORGENSTERN_USE_PATCH_AGENT",
            "MORGENSTERN_USE_CANON_GUARD",
            "MORGENSTERN_USE_MULTI_AGENT_AUDIT",
            "MORGENSTERN_USE_SQLITE_VEC",
        ]
        lineas = [
            "```",
            "╔══════════════════════════════════════════════════════════╗",
            "║              ⚙️ CONFIGURACIÓN DE ENTORNO                 ║",
            "╚══════════════════════════════════════════════════════════╝",
            "```",
            "",
        ]
        for var in vars_relevantes:
            valor = os.getenv(var, "<no configurado>")
            if "KEY" in var:
                valor = "***" if valor else "<no configurado>"
            lineas.append(f"- **{var}**: `{valor}`")
        lineas.extend(
            [
                "",
                "---",
                "",
                "[dim]Variables cargadas desde .env. Reinicia la TUI tras modificarlas.[/dim]",
            ]
        )
        self.query_one("#visor", Markdown).update("\n".join(lineas))
        self.action_tab("explorador")

    def _cmd_tema(self, args: list[str]) -> None:
        """Alterna entre modo claro y oscuro."""
        del args  # No se usan.
        self.dark = not self.dark  # type: ignore[has-type]
        modo = "oscuro" if self.dark else "claro"
        self.notify(f"Tema cambiado a {modo}", title="Tema", timeout=3)

    def _cmd_exportar(self, args: list[str]) -> None:
        """Exporta capítulo, arco u obra a EPUB o Markdown."""
        if not self.active_project:
            self.notify("Selecciona un proyecto para exportar.", severity="warning")
            return
        proyecto = self.active_project
        if proyecto is None:
            return

        alcances = {"capitulo", "capítulo", "arco", "obra"}
        formatos = {"epub", "md", "markdown"}

        alcance: str | None = None
        formato: str = "epub"
        resto: list[str] = []

        for token in args:
            token_l = token.lower()
            if token_l in alcances and alcance is None:
                alcance = token_l
            elif token_l in formatos:
                formato = token_l
            else:
                resto.append(token)

        if alcance is None:
            tipo_nodo = self.active_node.tipo if self.active_node else "obra"
            if tipo_nodo in {"capitulo", "version", "archivo"}:
                alcance = "capitulo"
            elif tipo_nodo == "arco":
                alcance = "arco"
            else:
                alcance = "obra"

        arco = self.active_node.arco if self.active_node else None
        capitulo = self.active_node.capitulo if self.active_node else None

        if alcance in {"capitulo", "capítulo"}:
            if not arco or not capitulo:
                self.notify(
                    "Selecciona un capítulo en el explorador para exportarlo.",
                    severity="warning",
                )
                return
            task = self._exportar_capitulo(proyecto, arco, capitulo, formato)
        elif alcance == "arco":
            if not arco:
                self.notify(
                    "Selecciona un arco en el explorador para exportarlo.",
                    severity="warning",
                )
                return
            task = self._exportar_arco(proyecto, arco, formato)
        else:
            task = self._exportar_obra(proyecto, formato)

        asyncio.create_task(self._tarea_con_progreso(task))

    async def _exportar_capitulo(
        self, proyecto: str, arco: str, capitulo: str, formato: str
    ) -> None:
        try:
            if formato in {"md", "markdown"}:
                ruta = tui_services.servicio_exportar_markdown(
                    proyecto, arco=arco, capitulo=capitulo
                )
            else:
                ruta = tui_services.servicio_compilar_capitulo(
                    proyecto, arco, capitulo
                )
            self._log(f"[green]Exportado:[/green] {ruta}")
            self.notify(f"Capítulo exportado a {ruta.name}", title="Exportar", timeout=4)
        except Exception as exc:
            self._log(f"[red]Error exportando capítulo: {exc}[/red]")
            self.notify(f"Exportación fallida: {exc}", severity="error", timeout=6)

    async def _exportar_arco(self, proyecto: str, arco: str, formato: str) -> None:
        try:
            if formato in {"md", "markdown"}:
                ruta = tui_services.servicio_exportar_markdown(proyecto, arco=arco)
            else:
                ruta = tui_services.servicio_compilar_arco(proyecto, arco)
            self._log(f"[green]Exportado:[/green] {ruta}")
            self.notify(f"Arco exportado a {ruta.name}", title="Exportar", timeout=4)
        except Exception as exc:
            self._log(f"[red]Error exportando arco: {exc}[/red]")
            self.notify(f"Exportación fallida: {exc}", severity="error", timeout=6)

    async def _exportar_obra(self, proyecto: str, formato: str) -> None:
        try:
            if formato in {"md", "markdown"}:
                ruta = tui_services.servicio_exportar_markdown(proyecto)
            else:
                ruta = tui_services.servicio_compilar_proyecto(proyecto)
            self._log(f"[green]Exportado:[/green] {ruta}")
            self.notify(f"Obra exportada a {ruta.name}", title="Exportar", timeout=4)
        except Exception as exc:
            self._log(f"[red]Error exportando obra: {exc}[/red]")
            self.notify(f"Exportación fallida: {exc}", severity="error", timeout=6)

    def _cmd_info(self, args: list[str]) -> None:
        """Muestra versión, entorno y estado actual."""
        del args  # No se usan.
        import platform

        from herramientas import __version__

        lineas = [
            "```",
            "╔══════════════════════════════════════════════════════════╗",
            "║              ✦ MORGENSTERN FACTORÍA v13.0 ✦              ║",
            "║         Motor literario automatizado · TUI               ║",
            "╚══════════════════════════════════════════════════════════╝",
            "```",
            "",
            "## Especificaciones",
            "",
            f"- **Versión:** `{__version__}`",
            f"- **Python:** `{platform.python_version()}`",
            f"- **Sistema:** `{platform.system()} {platform.release()}`",
            f"- **Proveedor LLM:** `{os.getenv('LLM_PROVIDER', 'no configurado')}`",
            f"- **Modelo:** `{os.getenv('LLM_MODEL', 'predeterminado')}`",
            f"- **Proyecto activo:** `{self.active_project or 'ninguno'}`",
            f"- **Nodo activo:** `{self.active_node.tipo if self.active_node else 'ninguno'}`",
            f"- **Modo de vuelo:** `{self.state_machine.modo.name}`",
            "",
            "## Atajos",
            "",
            "`1` Explorador · `2` Consola · `3` Chat · `/` Paleta de comandos · `q` Salir",
            "",
            "---",
            "[dim]Escribe /help para la lista completa de comandos.[/dim]",
        ]
        self.query_one("#visor", Markdown).update("\n".join(lineas))
        self.action_tab("explorador")

    def _cmd_artefactos(self, args: list[str]) -> None:
        del args  # No se usan.
        if not self.active_project:
            self.notify("Selecciona un proyecto.", severity="warning")
            return
        servicio = ArtifactService(self.active_project)
        artefactos = servicio.listar_artefactos()
        if not artefactos:
            self._log("[yellow]No hay artefactos en staging.[/yellow]")
            return
        self._log("[b]Artefactos en staging:[/b]")
        for art in artefactos:
            self._log(f"- {art.task_id} ({art.tipo}) {art.arco}/{art.capitulo}")

    def _cmd_status(self, args: list[str]) -> None:
        del args  # No se usan.
        if not self.active_project:
            self.notify("Selecciona un proyecto.", severity="warning")
            return
        try:
            dashboard = DashboardService(
                self.active_project,
                task_registry=self.task_registry,
            )
            estado = dashboard.estado_proyecto()
            lineas = [f"# Estado del proyecto: {estado['proyecto']}\n"]
            lineas.append(
                f"- **Capítulos:** {estado['capitulos_con_texto']}/{estado['capitulos_total']} "
                f"({estado['progreso_porcentaje']}%)"
            )
            lineas.append(f"- **Palabras totales:** {estado['palabras_totales']}")
            lineas.append(f"- **Artefactos en staging:** {estado['artefactos_en_staging']}")
            lineas.append(
                f"- **Tareas aprobadas pendientes:** {estado['tareas_pendientes_aprobadas']}"
            )
            lineas.append("")
            lineas.append("## Progreso por arco")
            for arco in estado["detalle_arcos"]:
                lineas.append(
                    f"- **{arco['nombre']}:** {arco['con_texto']}/{arco['total']} "
                    f"({arco['progreso']}%) — {arco['palabras']} palabras"
                )
            self.query_one("#visor", Markdown).update("\n".join(lineas))
            self.action_tab("explorador")
        except Exception as exc:
            self.notify(f"No se pudo generar el estado: {exc}", severity="error")

    def _cmd_costes(self, args: list[str]) -> None:
        del args  # No se usan.
        if not self.active_project:
            self.notify("Selecciona un proyecto.", severity="warning")
            return
        try:
            dashboard = DashboardService(self.active_project)
            costes = dashboard.resumen_costes()
            lineas = ["# Costes de producción\n"]
            lineas.append(f"- **Tokens de entrada:** {costes.tokens_entrada}")
            lineas.append(f"- **Tokens de salida:** {costes.tokens_salida}")
            lineas.append(f"- **Tokens totales:** {costes.tokens_total}")
            lineas.append(f"- **Iteraciones LLM:** {costes.iteraciones}")
            lineas.append(f"- **Dinero quemado (USD):** ${costes.dinero_quemado_usd:.4f}")
            if costes.presupuesto_usd:
                pct = costes.porcentaje_presupuesto()
                presupuesto = f"${costes.presupuesto_usd:.2f} ({pct:.1f}% usado)"
                lineas.append(f"- **Presupuesto:** {presupuesto}")
            self.query_one("#visor", Markdown).update("\n".join(lineas))
            self.action_tab("explorador")
        except Exception as exc:
            self.notify(f"No se pudieron cargar costes: {exc}", severity="error")

    def _cmd_dashboard(self, args: list[str]) -> None:
        del args  # No se usan.
        if not self.active_project:
            self.notify("Selecciona un proyecto.", severity="warning")
            return
        self.push_screen(DashboardScreen(self.active_project))

    def _cmd_aceptar(self, args: list[str]) -> None:
        if not args:
            self.notify("Uso: /aceptar <task_id>", severity="warning")
            return
        self._aplicar_artefacto(args[0])

    def _cmd_denegar(self, args: list[str]) -> None:
        if not args:
            self.notify("Uso: /denegar <task_id>", severity="warning")
            return
        self._rechazar_artefacto(args[0])

    def _cmd_modificar(self, args: list[str]) -> None:
        if len(args) < 2:
            self.notify("Uso: /modificar <task_id> <feedback>", severity="warning")
            return
        task_id = args[0]
        feedback = " ".join(args[1:])
        if not self.active_project:
            self.notify("Selecciona un proyecto.", severity="warning")
            return
        try:
            servicio = ArtifactService(self.active_project)
            servicio.modificar(task_id, feedback)
            self.notify(f"Feedback guardado para '{task_id}'", title="Artefacto", timeout=4)
            self._focus_command_with_text("/redactar ")
        except Exception as exc:
            self.notify(f"No se pudo modificar: {exc}", title="Artefacto", severity="error")

    def _cmd_revert(self, args: list[str]) -> None:
        if not args:
            self.notify("Uso: /revert <task_id>", severity="warning")
            return
        task_id = args[0]
        if not self.active_project:
            self.notify("Selecciona un proyecto.", severity="warning")
            return
        try:
            servicio = ArtifactService(self.active_project)
            ruta = servicio.revertir(task_id)
            self.task_registry.marcar_fallida(task_id)
            self.notify(f"Revertido a {ruta.name}", title="Artefacto", timeout=4)
            self._log(f"[green]Revertido {task_id} → {ruta}[/green]")
        except Exception as exc:
            self.notify(f"No se pudo revertir: {exc}", title="Artefacto", severity="error")

    def _cmd_plan(self, args: list[str]) -> None:
        if not self.active_project:
            self.notify("Selecciona un proyecto.", severity="warning")
            return
        descripcion = " ".join(args) or "Producir capítulos pendientes"
        self.task_registry.limpiar()
        ruta_arcos = paths_mod.ruta_proyecto(self.active_project) / "arcos"
        if ruta_arcos.exists():
            for ruta_arco in sorted(ruta_arcos.iterdir()):
                if not ruta_arco.is_dir():
                    continue
                ruta_capitulos = ruta_arco / "capitulos"
                if not ruta_capitulos.exists():
                    continue
                for ruta_cap in sorted(ruta_capitulos.iterdir()):
                    if not ruta_cap.is_dir():
                        continue
                    self.task_registry.agregar(
                        proyecto=self.active_project,
                        arco=ruta_arco.name,
                        capitulo=ruta_cap.name,
                        modo="escritura",
                        descripcion=descripcion,
                    )
        self.state_machine.transicionar(FlightMode.PLANNING)
        self._actualizar_status_bar()
        self._mostrar_todo_list()
        self.notify(
            "Modo planificador activado. Marca las tareas a ejecutar.",
            title="Plan",
            timeout=4,
        )

    def _cmd_auto(self, args: list[str]) -> None:
        del args  # No se usan.
        if self.state_machine.es(FlightMode.AUTO_RUNNING):
            self.notify("El piloto automático ya está activo.", severity="warning")
            return
        if not self.active_project:
            self.notify(
                "Selecciona un proyecto antes de activar el piloto automático.",
                severity="warning",
            )
            return
        self.state_machine.transicionar(FlightMode.AUTO_RUNNING)
        self._actualizar_status_bar()
        self.notify("Piloto automático activado.", title="Auto", timeout=4)
        asyncio.create_task(self._ejecutar_tareas_auto())

    def _cmd_stop(self, args: list[str]) -> None:
        del args  # No se usan.
        if self._autopilot_worker:
            self._autopilot_worker.detener()
        self.state_machine.transicionar(FlightMode.AUTO_HALTED)
        self._actualizar_status_bar()
        self.notify("Piloto automático detenido.", title="Auto", timeout=4)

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
        self.action_tab("explorador")

    def action_focus_command(self) -> None:
        self.query_one("#command-input", Input).focus()

    def _focus_command_with_text(self, texto: str) -> None:
        input_cmd = self.query_one("#command-input", Input)
        input_cmd.value = texto
        input_cmd.focus()

    def _crear_proyecto_demo(self) -> None:
        from herramientas import bricks

        try:
            ruta = bricks.init_proyecto(slug="demo", nombre="Proyecto de demostración")
            self.notify(f"Demo creado en {ruta}", title="Demo", timeout=4)
            self.call_later(self._cargar_explorador)
        except Exception as exc:
            self.notify(
                f"No se pudo crear el demo: {exc}",
                title="Error",
                severity="error",
                timeout=6,
            )

    def action_tab(self, tab_id: str) -> None:
        tabs = self.query_one(TabbedContent)
        mapping = {
            "explorador": "explorador-tab",
            "consola": "consola-tab",
            "chat": "chat-tab",
        }
        tabs.active = mapping.get(tab_id, tab_id)

    # ── Chat con agente ──────────────────────────────────────
    async def _enviar_chat(self, mensaje: str) -> None:
        """Envía un mensaje al agente usando streaming por defecto."""
        await self._enviar_chat_stream(mensaje)

    async def _enviar_chat_stream(self, mensaje: str) -> None:
        """Chat directo con streaming de tokens y separación de pensamiento."""
        if not mensaje:
            return
        if not self.active_project:
            self._chat(
                "agente",
                "Selecciona un proyecto en el explorador para chatear con el agente.",
            )
            return
        if not self.llm_client:
            self._chat(
                "agente",
                "El cliente LLM no está disponible. Configura LLM_PROVIDER=mock o una API key.",
            )
            return

        self._chat("user", mensaje)
        tabs = self.query_one(TabbedContent)
        tabs.active = "chat-tab"

        # Compactación de memoria si el historial es muy largo.
        await self._compactar_memoria_si_necesario()

        system = self._cargar_system_prompt()
        contexto = await self._construir_contexto_chat(mensaje)
        prompt = "\n\n".join([*contexto, f"Usuario: {mensaje}"])
        prompt = self._context_shield.proteger_texto(prompt)

        log = self.query_one("#chat-log", RichLog)
        prefijo = f"[{self._ahora()}] [bold green]Agente:[/bold green] "
        log.write(prefijo, shrink=True)
        self._mostrar_progreso(True)

        respuesta_completa = ""
        pensamiento = ""
        en_pensamiento = False
        from rich.markup import escape
        try:
            async for token in self.llm_client.generate_stream(system, prompt):
                if en_pensamiento:
                    if "</think>" in token:
                        parte_pensamiento, _, resto = token.partition("</think>")
                        pensamiento += parte_pensamiento
                        if parte_pensamiento:
                            log.write(f"[dim]{escape(parte_pensamiento)}[/dim]", shrink=True)
                        respuesta_completa += resto
                        en_pensamiento = False
                        if resto:
                            log.write(resto, shrink=True)
                    else:
                        pensamiento += token
                        log.write(f"[dim]{escape(token)}[/dim]", shrink=True)
                else:
                    if "<think>" in token:
                        antes, _, resto = token.partition("<think>")
                        respuesta_completa += antes
                        if antes:
                            log.write(antes, shrink=True)
                        if "</think>" in resto:
                            pensamiento_texto, _, despues = resto.partition("</think>")
                            pensamiento += pensamiento_texto
                            if pensamiento_texto:
                                log.write(f"[dim]{escape(pensamiento_texto)}[/dim]", shrink=True)
                            respuesta_completa += despues
                            if despues:
                                log.write(despues, shrink=True)
                        else:
                            en_pensamiento = True
                            pensamiento += resto
                            log.write(f"[dim]{escape(resto)}[/dim]", shrink=True)
                    else:
                        respuesta_completa += token
                        log.write(token, shrink=True)

            if en_pensamiento:
                # Etiqueta <think> no cerrada: todo el buffer es razonamiento.
                pensamiento = pensamiento.strip()

            log.write("")
            pensamiento_limpio = pensamiento.strip() or None
            texto_limpio = respuesta_completa.strip()
            if pensamiento_limpio:
                self._mostrar_pensamiento_chat(pensamiento_limpio)
            self.chat_history.append(
                {
                    "rol": "agente",
                    "mensaje": texto_limpio,
                    "pensamiento": pensamiento_limpio,
                    "timestamp": self._ahora(),
                }
            )
            self._guardar_chat_activo()
        except BudgetExceededError as exc:
            self._chat("system", f"🚨 Freno de emergencia: {exc}")
            self.notify(str(exc), title="Budget Guard", severity="error", timeout=10)
        except Exception as exc:
            self._chat("agente", f"Error en streaming: {exc}")
        finally:
            self._mostrar_progreso(False)

    def _mostrar_pensamiento_chat(self, pensamiento: str) -> None:
        """Muestra el razonamiento del modelo en un acordeón plegable."""
        try:
            panel = self.query_one("#chat-panel", ChatPanel)
            panel.mostrar_pensamiento(pensamiento)
        except Exception as exc:
            self._log(f"[yellow]No se pudo mostrar el pensamiento: {exc}[/yellow]")

    def _ahora(self) -> str:
        import time

        return time.strftime("%H:%M")

    def _guardar_costes_chat(self, cost: Any) -> None:
        """Persiste los tokens consumidos por el chat en el dashboard."""
        if not self.active_project or cost.tokens_total <= 0:
            return
        try:
            dashboard = DashboardService(self.active_project)
            dashboard.agregar_coste(
                cost.tokens_entrada,
                cost.tokens_salida,
                cost.dinero_quemado_usd,
            )
        except Exception as exc:
            self._log(f"[yellow]No se pudieron guardar costes: {exc}[/yellow]")

    async def _compactar_memoria_si_necesario(self) -> None:
        """Resume el historial de chat si supera el umbral de tokens."""
        nodo = self.active_node
        if not nodo or not nodo.arco or not nodo.capitulo:
            return
        compactor = MemoryCompactor(llm_client=self.llm_client)
        if not compactor.necesita_compactar(self.chat_history):
            return
        try:
            resultado = await compactor.compactar(
                self.chat_history,
                proyecto=nodo.proyecto or self.active_project or "",
                arco=nodo.arco,
                capitulo=nodo.capitulo,
                sesion=self.chat_session,
            )
            self._chat(
                "system",
                f"Memoria compactada ({resultado.mensajes_resumidos} mensajes).",
            )
        except Exception as exc:
            self._log(f"[yellow]No se pudo compactar memoria: {exc}[/yellow]")

    async def _construir_contexto_chat(self, mensaje: str) -> list[str]:
        """Devuelve líneas de contexto para el agente multi-step."""
        lineas: list[str] = []
        if self.active_project:
            lineas.append(f"Proyecto activo: {self.active_project}")
        if self.active_node:
            lineas.append(f"Nodo activo: {self.active_node.tipo}")
            if self.active_node.arco:
                lineas.append(f"Arco: {self.active_node.arco}")
            if self.active_node.capitulo:
                lineas.append(f"Capítulo: {self.active_node.capitulo}")
        lineas.append(f"Modo de vuelo: {self.state_machine.modo.name}")

        # Recuperación de contexto relevante del proyecto.
        try:
            recuperador = ContextRetriever(proyecto=self.active_project or "")
            recuperados = await recuperador.recuperar(mensaje, top_k=3)
            if recuperados:
                lineas.append("Documentos relevantes del proyecto:")
                for doc in recuperados:
                    lineas.append(f"- {doc.ruta} (score {doc.score})")
                    lineas.append(f"  {doc.fragmento[:300].replace(chr(10), ' ')}")
        except Exception as exc:
            self._log(f"[yellow]Recuperación de contexto falló: {exc}[/yellow]")

        return lineas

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
    def action_redactar(self) -> None:
        scope = self._requiere_capitulo("redactar")
        if scope is None:
            return
        proyecto, arco, capitulo = scope
        self._log(f"Lanzando orquestador para {proyecto}/{arco}/{capitulo}...")
        task = self._redactar_capitulo(proyecto, arco, capitulo)
        asyncio.create_task(self._tarea_con_progreso(task))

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
            self.call_later(self._cargar_explorador)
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

    def action_auditar(self) -> None:
        scope = self._requiere_capitulo("auditar")
        if scope is None:
            return
        proyecto, arco, capitulo = scope
        task = self._auditar_capitulo(proyecto, arco, capitulo)
        asyncio.create_task(self._tarea_con_progreso(task))

    async def _auditar_capitulo(self, proyecto: str, arco: str, capitulo: str) -> None:
        texto = await tui_services.servicio_auditar_capitulo(proyecto, arco, capitulo)
        self._log("[b]Auditoría narrativa:[/b]")
        self._log(texto)

    def action_validar(self) -> None:
        scope = self._requiere_capitulo("validar")
        if scope is None:
            return
        proyecto, arco, capitulo = scope
        task = self._validar_capitulo(proyecto, arco, capitulo)
        asyncio.create_task(self._tarea_con_progreso(task))

    async def _validar_capitulo(self, proyecto: str, arco: str, capitulo: str) -> None:
        ok = tui_services.servicio_validar_capitulo(proyecto, arco, capitulo)
        color = "green" if ok else "red"
        self._log(f"[{color}]Validación {'APROBADA' if ok else 'RECHAZADA'}[/{color}]")

    def action_compilar(self) -> None:
        if not self._requiere_proyecto("compilar"):
            return
        proyecto = self.active_project
        if proyecto is None:
            return
        task = self._compilar_proyecto(proyecto)
        asyncio.create_task(self._tarea_con_progreso(task))

    async def _compilar_proyecto(self, proyecto: str) -> None:
        ruta_salida = tui_services.servicio_compilar_proyecto(proyecto)
        self.notify(f"EPUB generado: {ruta_salida.name}", title="Compilador", timeout=4)
        self._log(f"[green]EPUB generado: {ruta_salida}[/green]")

    def action_audio(self) -> None:
        if not self._requiere_proyecto("audio"):
            return
        proyecto = self.active_project
        if proyecto is None:
            return
        self.notify("Renderizando audio en segundo plano...", title="Audio", timeout=4)
        asyncio.create_task(self._renderizar_audio(proyecto))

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

    def action_video(self) -> None:
        if not self._requiere_proyecto("video"):
            return
        proyecto = self.active_project
        if proyecto is None:
            return
        self.notify("Renderizando video en segundo plano...", title="Video", timeout=4)
        asyncio.create_task(self._renderizar_video(proyecto))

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

    def action_exportar(self) -> None:
        if not self._requiere_proyecto("exportar"):
            return
        proyecto = self.active_project
        if proyecto is None:
            return
        self.notify("Exportando entregables (EPUB + audio + vídeo)...", title="Exportar", timeout=4)
        asyncio.create_task(self._exportar_entregables(proyecto))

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

    def action_inyectar(self) -> None:
        scope = self._requiere_capitulo("inyectar")
        if scope is None:
            return
        proyecto, arco, capitulo = scope
        task = self._inyectar_cambios(proyecto, arco, capitulo)
        asyncio.create_task(self._tarea_con_progreso(task))

    async def _inyectar_cambios(self, proyecto: str, arco: str, capitulo: str) -> None:
        ruta = await tui_services.servicio_reescribir_capitulo(proyecto, arco, capitulo)
        self.notify(f"Cambios aplicados: {ruta.name}", title="Injector", timeout=4)
        self.call_later(self._cargar_explorador)

    # ── Comandos de bricks ───────────────────────────────────
    def _cmd_init(self, args: list[str]) -> None:
        try:
            slug = args[0]
        except IndexError:
            self._log("[red]Uso: /init <slug> [--nombre N][/red]")
            return
        nombre = None
        if "--nombre" in args:
            idx = args.index("--nombre")
            with contextlib.suppress(IndexError):
                nombre = args[idx + 1]
        try:
            ruta = tui_services.servicio_init_proyecto(slug=slug, nombre=nombre or slug)
            self.notify(f"Proyecto creado: {ruta.name}", title="Bricks", timeout=4)
            self.call_later(self._cargar_explorador)
        except Exception as exc:
            self.notify(
                f"Error creando proyecto: {exc}",
                title="Bricks",
                severity="error",
                timeout=6,
            )

    def _cmd_arco(self, args: list[str]) -> None:
        if len(args) < 3:
            self._log("[red]Uso: /arco <proyecto> <slug> <titulo>[/red]")
            return
        proyecto, slug, titulo = args[0], args[1], " ".join(args[2:])
        try:
            ruta = tui_services.servicio_crear_arco(proyecto=proyecto, slug=slug, titulo=titulo)
            self.notify(f"Arco creado: {ruta.name}", title="Bricks", timeout=4)
            self.call_later(self._cargar_explorador)
        except Exception as exc:
            self.notify(
                f"Error creando arco: {exc}",
                title="Bricks",
                severity="error",
                timeout=6,
            )

    def _cmd_capitulo(self, args: list[str]) -> None:
        if len(args) < 4:
            self._log("[red]Uso: /capitulo <proyecto> <arco> <slug> <titulo>[/red]")
            return
        proyecto, arco, slug = args[0], args[1], args[2]
        titulo = " ".join(args[3:])
        try:
            ruta = tui_services.servicio_crear_capitulo(
                proyecto=proyecto, arco=arco, slug=slug, titulo=titulo
            )
            self.notify(f"Capítulo creado: {ruta.name}", title="Bricks", timeout=4)
            self.call_later(self._cargar_explorador)
        except Exception as exc:
            self.notify(
                f"Error creando capítulo: {exc}",
                title="Bricks",
                severity="error",
                timeout=6,
            )

    def _cmd_personaje(self, args: list[str]) -> None:
        if len(args) < 2:
            self._log("[red]Uso: /personaje <proyecto> <nombre> [--rol R][/red]")
            return
        proyecto = args[0]
        nombre = " ".join(args[1:])
        rol = "secundario"
        if "--rol" in args:
            idx = args.index("--rol")
            with contextlib.suppress(IndexError):
                rol = args[idx + 1]
                nombre = " ".join(args[1:idx])
        try:
            ruta = tui_services.servicio_crear_personaje(proyecto=proyecto, nombre=nombre, rol=rol)
            self.notify(f"Personaje creado: {ruta.name}", title="Bricks", timeout=4)
            self.call_later(self._cargar_explorador)
        except Exception as exc:
            self.notify(
                f"Error creando personaje: {exc}",
                title="Bricks",
                severity="error",
                timeout=6,
            )


def main() -> None:
    config.configurar_logging()
    app = MorgensternTUI()
    app.run()


if __name__ == "__main__":
    main()
