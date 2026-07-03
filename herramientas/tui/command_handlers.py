"""Controladores de comandos slash para la TUI de MORGENSTERN.

Separa la lógica de negocio de los comandos slash del core visual de la
aplicación Textual. Cada handler recibe la app a través de ``self.app`` y
delega en ella para cualquier interacción con la UI.
"""

from __future__ import annotations

import asyncio
import contextlib
import os
from typing import Any

from textual.widgets import Markdown, RichLog, Tree

from herramientas import paths as paths_mod
from herramientas import tui_services
from herramientas.services import ArtifactService, DashboardService, FlightMode
from herramientas.tui.screens.dashboard import DashboardScreen
from herramientas.tui.screens.session_select import SessionSelectScreen
from herramientas.tui.screens.system_prompt_screen import SystemPromptScreen
from herramientas.tui.widgets.chat_panel import ChatPanel
from herramientas.tui.widgets.explorer_panel import ExplorerPanel


class TUICommandHandlers:
    """Handlers para comandos slash de la TUI.

    Args:
        app: Instancia de :class:`MorgensternTUI` a la que se delegan las
            interacciones visuales y de estado.
    """

    def __init__(self, app: Any) -> None:
        self.app = app

    def _log(self, mensaje: str) -> None:
        """Delega el log en la aplicación."""
        self.app._log(mensaje)

    # ── Bricks ───────────────────────────────────────────────

    def _cmd_init(self, args: list[str]) -> None:
        """Crea un nuevo proyecto."""
        try:
            slug = args[0]
        except IndexError:
            self.app._log("[red]Uso: /init <slug> [--nombre N][/red]")
            return
        nombre = None
        if "--nombre" in args:
            idx = args.index("--nombre")
            with contextlib.suppress(IndexError):
                nombre = args[idx + 1]
        try:
            ruta = tui_services.servicio_init_proyecto(slug=slug, nombre=nombre or slug)
            self.app.notify(f"Proyecto creado: {ruta.name}", title="Bricks", timeout=4)
            self.app.call_later(self.app.explorer_manager._cargar_explorador)
        except Exception as exc:
            self.app.notify(
                f"Error creando proyecto: {exc}",
                title="Bricks",
                severity="error",
                timeout=6,
            )

    def _cmd_arco(self, args: list[str]) -> None:
        """Crea un nuevo arco narrativo."""
        if len(args) < 3:
            self.app._log("[red]Uso: /arco <proyecto> <slug> <titulo>[/red]")
            return
        proyecto, slug, titulo = args[0], args[1], " ".join(args[2:])
        try:
            ruta = tui_services.servicio_crear_arco(proyecto=proyecto, slug=slug, titulo=titulo)
            self.app.notify(f"Arco creado: {ruta.name}", title="Bricks", timeout=4)
            self.app.call_later(self.app.explorer_manager._cargar_explorador)
        except Exception as exc:
            self.app.notify(
                f"Error creando arco: {exc}",
                title="Bricks",
                severity="error",
                timeout=6,
            )

    def _cmd_capitulo(self, args: list[str]) -> None:
        """Crea un nuevo capítulo."""
        if len(args) < 4:
            self.app._log("[red]Uso: /capitulo <proyecto> <arco> <slug> <titulo>[/red]")
            return
        proyecto, arco, slug = args[0], args[1], args[2]
        titulo = " ".join(args[3:])
        try:
            ruta = tui_services.servicio_crear_capitulo(
                proyecto=proyecto, arco=arco, slug=slug, titulo=titulo
            )
            self.app.notify(f"Capítulo creado: {ruta.name}", title="Bricks", timeout=4)
            self.app.call_later(self.app.explorer_manager._cargar_explorador)
        except Exception as exc:
            self.app.notify(
                f"Error creando capítulo: {exc}",
                title="Bricks",
                severity="error",
                timeout=6,
            )

    def _cmd_personaje(self, args: list[str]) -> None:
        """Crea un nuevo personaje."""
        if len(args) < 2:
            self.app._log("[red]Uso: /personaje <proyecto> <nombre> [--rol R][/red]")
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
            ruta = tui_services.servicio_crear_personaje(
                proyecto=proyecto, nombre=nombre, rol=rol
            )
            self.app.notify(f"Personaje creado: {ruta.name}", title="Bricks", timeout=4)
            self.app.call_later(self.app.explorer_manager._cargar_explorador)
        except Exception as exc:
            self.app.notify(
                f"Error creando personaje: {exc}",
                title="Bricks",
                severity="error",
                timeout=6,
            )

    # ── Edición ──────────────────────────────────────────────

    def _cmd_help(self, args: list[str]) -> None:
        """Muestra la ayuda formateada en el visor."""
        del args  # No se usan.
        self.app._mostrar_ayuda()

    def _cmd_system(self, args: list[str]) -> None:
        """Abre un editor modal para el system prompt del proyecto activo."""
        del args  # No se usan, se mantiene la firma uniforme.
        proyecto = self.app.active_project
        ruta = self.app._ruta_system_prompt(proyecto)
        contenido = self.app._cargar_system_prompt()

        def _guardar(texto: str | None) -> None:
            if texto is None:
                return
            if not texto.strip():
                self.app.notify("El system prompt no puede estar vacío", severity="warning")
                return
            ruta.parent.mkdir(parents=True, exist_ok=True)
            try:
                ruta.write_text(texto, encoding="utf-8")
                destino = "proyecto" if proyecto else "global"
                self.app.notify(
                    f"System prompt guardado ({destino})",
                    title="System Prompt",
                    timeout=4,
                )
            except Exception as exc:
                self.app.notify(
                    f"No se pudo guardar el system prompt: {exc}",
                    title="System Prompt",
                    severity="error",
                    timeout=6,
                )

        self.app.push_screen(
            SystemPromptScreen(ruta=ruta, contenido_inicial=contenido),
            callback=_guardar,
        )

    def _cmd_redactar(self, args: list[str]) -> None:
        """Orquesta el capítulo activo."""
        del args  # No se usan.
        self.app.action_handlers.action_redactar()

    def _cmd_auditar(self, args: list[str]) -> None:
        """Audita el capítulo activo."""
        del args  # No se usan.
        self.app.action_handlers.action_auditar()

    def _cmd_compilar(self, args: list[str]) -> None:
        """Compila el proyecto activo a EPUB."""
        del args  # No se usan.
        self.app.action_handlers.action_compilar()

    def _cmd_validar(self, args: list[str]) -> None:
        """Valida el capítulo activo."""
        del args  # No se usan.
        self.app.action_handlers.action_validar()

    def _cmd_audio(self, args: list[str]) -> None:
        """Renderiza audio del proyecto activo."""
        del args  # No se usan.
        self.app.action_handlers.action_audio()

    def _cmd_video(self, args: list[str]) -> None:
        """Renderiza vídeo del proyecto activo."""
        del args  # No se usan.
        self.app.action_handlers.action_video()

    def _cmd_inyectar(self, args: list[str]) -> None:
        """Aplica cambios del cliente al capítulo activo."""
        del args  # No se usan.
        self.app.action_handlers.action_inyectar()

    # ── Chat y sesiones ──────────────────────────────────────

    def _cmd_chat(self, args: list[str]) -> None:
        """Envía un mensaje al agente o gestiona sesiones de chat."""
        if not args:
            self.app.notify(
                "Uso: /chat <mensaje> o /chat listar/nuevo/cargar/borrar/renombrar",
                title="Chat",
                severity="warning",
            )
            return
        sub = args[0].lower()
        if sub in {"nuevo", "listar", "cargar", "borrar", "renombrar"}:
            getattr(self.app.chat_manager, f"_chat_{sub}")(args[1:])
        else:
            asyncio.create_task(self.app.chat_manager._enviar_chat(" ".join(args)))

    def _cmd_stream(self, args: list[str]) -> None:
        """Chat con streaming de tokens."""
        if not args:
            self.app.notify("Uso: /stream <mensaje>", title="Stream", severity="warning")
            return
        asyncio.create_task(self.app.chat_manager._enviar_chat_stream(" ".join(args)))

    def _cmd_sesiones(self, args: list[str]) -> None:
        """Abre el selector de sesiones de chat."""
        del args  # No se usan.
        if not self.app.chat_manager._requiere_cap_chat():
            return

        def _cargar_seleccionada(nombre_sesion: str | None) -> None:
            if nombre_sesion:
                self.app.chat_session = nombre_sesion
                self.app.chat_manager._cargar_chat_activo()
                self.app._actualizar_status_bar()
                self.app.notify(f"Sesión '{nombre_sesion}' cargada", title="Chat", timeout=4)

        self.app.push_screen(
            SessionSelectScreen(app_instance=self.app),
            callback=_cargar_seleccionada,
        )

    def _cmd_adjuntar(self, args: list[str]) -> None:
        """Adjunta un archivo al input de chat."""
        del args  # No se usan.

        async def run_adjuntar() -> None:
            chat_input = self.app.query_one("#chat-input")
            if hasattr(chat_input, "adjuntar_archivo"):
                await chat_input.adjuntar_archivo()

        asyncio.create_task(run_adjuntar())

    # ── Consola y sesión ─────────────────────────────────────

    def _cmd_clear(self, args: list[str]) -> None:
        """Limpia el panel de consola."""
        del args  # No se usan.
        self.app.query_one("#consola", RichLog).clear()

    def _cmd_reload(self, args: list[str]) -> None:
        """Recarga el explorador de proyectos."""
        del args  # No se usan.
        self.app.explorer_manager._cargar_explorador()

    def _cmd_guardar(self, args: list[str]) -> None:
        """Fuerza el guardado del chat activo."""
        del args  # No se usan.
        self.app.chat_manager._guardar_chat_activo()
        self.app.notify("Chat guardado", title="Chat", timeout=3)

    def _cmd_compactar(self, args: list[str]) -> None:
        """Compacta manualmente la memoria del chat."""
        del args  # No se usan.
        asyncio.create_task(self.app.chat_manager._compactar_memoria_si_necesario())

    def _cmd_limpiar_chat(self, args: list[str]) -> None:
        """Limpia el historial visible del chat."""
        del args  # No se usan.
        self.app.chat_history.clear()
        self.app.query_one("#chat-panel", ChatPanel).query_one("#chat-log", RichLog).clear()

    def _cmd_tema(self, args: list[str]) -> None:
        """Alterna entre modo claro y oscuro."""
        del args  # No se usan.
        self.app.dark = not self.app.dark
        modo = "oscuro" if self.app.dark else "claro"
        self.app.notify(f"Tema cambiado a {modo}", title="Tema", timeout=3)

    def _cmd_modelo(self, args: list[str]) -> None:
        """Cambia de proveedor y/o modelo LLM en caliente."""
        if not args:
            cliente = self.app.llm_client
            proveedor = getattr(cliente, "proveedor", "ninguno") if cliente else "ninguno"
            modelo = getattr(cliente, "model", "ninguno") if cliente else "ninguno"
            self.app._log(f"Proveedor LLM: {proveedor} | Modelo: {modelo}")
            return
        if len(args) == 1:
            arg = args[0]
            if "/" in arg:
                proveedor, modelo = arg.split("/", 1)
            else:
                proveedor = None
                modelo = arg
        else:
            proveedor = args[0]
            modelo = " ".join(args[1:])
        self.app.cambiar_llm_config(proveedor or None, modelo or None)

    def _cmd_info(self, args: list[str]) -> None:
        """Muestra versión, entorno y estado actual."""
        del args  # No se usan.
        import platform

        from herramientas import __version__

        nodo = self.app.active_node.tipo if self.app.active_node else "ninguno"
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
            f"- **Proyecto activo:** `{self.app.active_project or 'ninguno'}`",
            f"- **Nodo activo:** `{nodo}`",
            f"- **Modo de vuelo:** `{self.app.state_machine.modo.name}`",
            "",
            "## Atajos",
            "",
            "`1` Explorador · `2` Consola · `3` Chat · `/` Paleta de comandos · `q` Salir",
            "",
            "---",
            "[dim]Escribe /help para la lista completa de comandos.[/dim]",
        ]
        self.app.query_one("#visor", Markdown).update("\n".join(lineas))
        self.app.action_handlers.action_tab("explorador")

    # ── Contexto ─────────────────────────────────────────────

    def _cmd_find(self, args: list[str]) -> None:
        """Busca nodos en el explorador."""
        if not args:
            self.app.notify("Uso: /find <patrón>", title="Buscar", severity="warning")
            return
        patron = " ".join(args).lower()
        panel = self.app.query_one("#explorador", ExplorerPanel)
        tree = panel.query_one(Tree)
        for nodo in self.app.explorer_manager._walk_tree(tree.root):
            if patron in ExplorerPanel._label_str(nodo).lower():
                nodo.expand()
                tree.select_node(nodo)
                self.app.action_handlers.action_tab("explorador")
                return
        self.app.notify(f"No se encontró '{patron}'", title="Buscar", severity="warning")

    def _cmd_resumen(self, args: list[str]) -> None:
        """Muestra el resumen del nodo activo."""
        del args  # No se usan.
        nodo = self.app.active_node
        if not nodo or not nodo.proyecto:
            self.app.notify("Selecciona un proyecto, arco o capítulo.", severity="warning")
            return
        base = paths_mod.ROOT_DIR / "proyectos" / nodo.proyecto
        if nodo.capitulo and nodo.arco:
            ruta = base / "arcos" / nodo.arco / "capitulos" / nodo.capitulo / "resumen_capitulo.md"
        elif nodo.arco:
            ruta = base / "arcos" / nodo.arco / "resumen_arco.md"
        else:
            ruta = base / "config_proyecto.md"
        self.app._mostrar_archivo(ruta)
        self.app.action_handlers.action_tab("explorador")

    def _cmd_personajes(self, args: list[str]) -> None:
        """Lista los personajes del proyecto activo."""
        del args  # No se usan.
        if not self.app.active_project:
            self.app.notify("Selecciona un proyecto.", severity="warning")
            return
        ruta = paths_mod.ROOT_DIR / "proyectos" / self.app.active_project / "personajes"
        if not ruta.exists():
            self.app._log("[yellow]No hay carpeta de personajes.[/yellow]")
            return
        nombres = sorted(p.name for p in ruta.iterdir() if p.is_dir())
        texto = "# Personajes\n\n" + (
            "\n".join(f"- {n}" for n in nombres) if nombres else "_Sin personajes_"
        )
        self.app.query_one("#visor", Markdown).update(texto)
        self.app.action_handlers.action_tab("explorador")

    def _cmd_mundo(self, args: list[str]) -> None:
        """Lista los archivos de mundo del proyecto activo."""
        del args  # No se usan.
        if not self.app.active_project:
            self.app.notify("Selecciona un proyecto.", severity="warning")
            return
        ruta = paths_mod.ROOT_DIR / "proyectos" / self.app.active_project / "mundo"
        if not ruta.exists():
            self.app._log("[yellow]No hay carpeta de mundo.[/yellow]")
            return
        archivos = sorted(ruta.rglob("*.md"))
        lineas = ["# Mundo y Configuración\n"]
        for archivo in archivos:
            rel = archivo.relative_to(ruta)
            lineas.append(f"- {rel}")
        self.app.query_one("#visor", Markdown).update("\n".join(lineas))
        self.app.action_handlers.action_tab("explorador")

    def _cmd_config(self, args: list[str]) -> None:
        """Muestra la configuración de entorno relevante."""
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
        self.app.query_one("#visor", Markdown).update("\n".join(lineas))
        self.app.action_handlers.action_tab("explorador")

    # ── Producción ───────────────────────────────────────────

    def _cmd_exportar(self, args: list[str]) -> None:
        """Exporta capítulo, arco u obra a EPUB o Markdown."""
        if not self.app.active_project:
            self.app.notify("Selecciona un proyecto para exportar.", severity="warning")
            return
        proyecto = self.app.active_project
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
            tipo_nodo = self.app.active_node.tipo if self.app.active_node else "obra"
            if tipo_nodo in {"capitulo", "version", "archivo"}:
                alcance = "capitulo"
            elif tipo_nodo == "arco":
                alcance = "arco"
            else:
                alcance = "obra"

        arco = self.app.active_node.arco if self.app.active_node else None
        capitulo = self.app.active_node.capitulo if self.app.active_node else None

        if alcance in {"capitulo", "capítulo"}:
            if not arco or not capitulo:
                self.app.notify(
                    "Selecciona un capítulo en el explorador para exportarlo.",
                    severity="warning",
                )
                return
            task = self.app._exportar_capitulo(proyecto, arco, capitulo, formato)
        elif alcance == "arco":
            if not arco:
                self.app.notify(
                    "Selecciona un arco en el explorador para exportarlo.",
                    severity="warning",
                )
                return
            task = self.app._exportar_arco(proyecto, arco, formato)
        else:
            task = self.app._exportar_obra(proyecto, formato)

        asyncio.create_task(self.app._tarea_con_progreso(task))

    # ── Artefactos y planificación ───────────────────────────

    def _cmd_artefactos(self, args: list[str]) -> None:
        """Lista los artefactos en staging."""
        del args  # No se usan.
        if not self.app.active_project:
            self.app.notify("Selecciona un proyecto.", severity="warning")
            return
        servicio = ArtifactService(self.app.active_project)
        artefactos = servicio.listar_artefactos()
        if not artefactos:
            self.app._log("[yellow]No hay artefactos en staging.[/yellow]")
            return
        self.app._log("[b]Artefactos en staging:[/b]")
        for art in artefactos:
            self.app._log(f"- {art.task_id} ({art.tipo}) {art.arco}/{art.capitulo}")

    def _cmd_aceptar(self, args: list[str]) -> None:
        """Aplica un artefacto al capítulo."""
        if not args:
            self.app.notify("Uso: /aceptar <task_id>", severity="warning")
            return
        self.app._aplicar_artefacto(args[0])

    def _cmd_denegar(self, args: list[str]) -> None:
        """Rechaza un artefacto."""
        if not args:
            self.app.notify("Uso: /denegar <task_id>", severity="warning")
            return
        self.app._rechazar_artefacto(args[0])

    def _cmd_modificar(self, args: list[str]) -> None:
        """Guarda feedback para refinar un artefacto."""
        if len(args) < 2:
            self.app.notify("Uso: /modificar <task_id> <feedback>", severity="warning")
            return
        task_id = args[0]
        feedback = " ".join(args[1:])
        if not self.app.active_project:
            self.app.notify("Selecciona un proyecto.", severity="warning")
            return
        try:
            servicio = ArtifactService(self.app.active_project)
            servicio.modificar(task_id, feedback)
            self.app.notify(f"Feedback guardado para '{task_id}'", title="Artefacto", timeout=4)
            self.app._focus_command_with_text("/redactar ")
        except Exception as exc:
            self.app.notify(f"No se pudo modificar: {exc}", title="Artefacto", severity="error")

    def _cmd_revert(self, args: list[str]) -> None:
        """Deshace una aplicación de artefacto."""
        if not args:
            self.app.notify("Uso: /revert <task_id>", severity="warning")
            return
        task_id = args[0]
        if not self.app.active_project:
            self.app.notify("Selecciona un proyecto.", severity="warning")
            return
        try:
            servicio = ArtifactService(self.app.active_project)
            ruta = servicio.revertir(task_id)
            self.app.task_registry.marcar_fallida(task_id)
            self.app.notify(f"Revertido a {ruta.name}", title="Artefacto", timeout=4)
            self.app._log(f"[green]Revertido {task_id} → {ruta}[/green]")
        except Exception as exc:
            self.app.notify(f"No se pudo revertir: {exc}", title="Artefacto", severity="error")

    def _cmd_plan(self, args: list[str]) -> None:
        """Activa el modo planificador."""
        if not self.app.active_project:
            self.app.notify("Selecciona un proyecto.", severity="warning")
            return
        descripcion = " ".join(args) or "Producir capítulos pendientes"
        self.app.task_registry.limpiar()
        ruta_arcos = paths_mod.ruta_proyecto(self.app.active_project) / "arcos"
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
                    self.app.task_registry.agregar(
                        proyecto=self.app.active_project,
                        arco=ruta_arco.name,
                        capitulo=ruta_cap.name,
                        modo="escritura",
                        descripcion=descripcion,
                    )
        self.app.state_machine.transicionar(FlightMode.PLANNING)
        self.app._actualizar_status_bar()
        self.app._mostrar_todo_list()
        self.app.notify(
            "Modo planificador activado. Marca las tareas a ejecutar.",
            title="Plan",
            timeout=4,
        )

    def _cmd_auto(self, args: list[str]) -> None:
        """Ejecuta tareas aprobadas en modo automático."""
        del args  # No se usan.
        if self.app.state_machine.es(FlightMode.AUTO_RUNNING):
            self.app.notify("El piloto automático ya está activo.", severity="warning")
            return
        if not self.app.active_project:
            self.app.notify(
                "Selecciona un proyecto antes de activar el piloto automático.",
                severity="warning",
            )
            return
        self.app.state_machine.transicionar(FlightMode.AUTO_RUNNING)
        self.app._actualizar_status_bar()
        self.app.notify("Piloto automático activado.", title="Auto", timeout=4)
        asyncio.create_task(self.app._ejecutar_tareas_auto())

    def _cmd_stop(self, args: list[str]) -> None:
        """Detiene el piloto automático."""
        del args  # No se usan.
        if self.app._autopilot_worker:
            self.app._autopilot_worker.detener()
        self.app.state_machine.transicionar(FlightMode.AUTO_HALTED)
        self.app._actualizar_status_bar()
        self.app.notify("Piloto automático detenido.", title="Auto", timeout=4)

    # ── Dashboard y métricas ─────────────────────────────────

    def _cmd_status(self, args: list[str]) -> None:
        """Muestra el estado del proyecto activo."""
        del args  # No se usan.
        if not self.app.active_project:
            self.app.notify("Selecciona un proyecto.", severity="warning")
            return
        try:
            dashboard = DashboardService(
                self.app.active_project,
                task_registry=self.app.task_registry,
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
            self.app.query_one("#visor", Markdown).update("\n".join(lineas))
            self.app.action_handlers.action_tab("explorador")
        except Exception as exc:
            self.app.notify(f"No se pudo generar el estado: {exc}", severity="error")

    def _cmd_costes(self, args: list[str]) -> None:
        """Muestra los costes de producción del proyecto activo."""
        del args  # No se usan.
        if not self.app.active_project:
            self.app.notify("Selecciona un proyecto.", severity="warning")
            return
        try:
            dashboard = DashboardService(self.app.active_project)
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
            self.app.query_one("#visor", Markdown).update("\n".join(lineas))
            self.app.action_handlers.action_tab("explorador")
        except Exception as exc:
            self.app.notify(f"No se pudieron cargar costes: {exc}", severity="error")

    def _cmd_dashboard(self, args: list[str]) -> None:
        """Abre el dashboard de producción."""
        del args  # No se usan.
        if not self.app.active_project:
            self.app.notify("Selecciona un proyecto.", severity="warning")
            return
        self.app.push_screen(DashboardScreen(self.app.active_project))

    # ── Utilidades y demos ───────────────────────────────────

    def _cmd_prueba(self, args: list[str]) -> None:
        """Ejecuta una demo de integración con Kimi."""
        del args  # No se usan.

        async def run_prueba() -> None:
            self.app._log("[bold yellow]Iniciando demo de integración con Kimi...[/bold yellow]")
            from herramientas.services.demo_tester import ejecutar_demo_completo

            exito, mensaje = await ejecutar_demo_completo(on_log_fn=self.app._log)
            if exito:
                self.app._log(f"[bold green]Prueba superada con éxito: {mensaje}[/bold green]")
                self.app.notify(
                    "Prueba de Kimi completada con éxito",
                    title="Prueba",
                    severity="information",
                )
            else:
                self.app._log(f"[bold red]Fallo en la prueba: {mensaje}[/bold red]")
                self.app.notify(
                    f"Prueba fallida: {mensaje}", title="Prueba", severity="error"
                )

        asyncio.create_task(run_prueba())
