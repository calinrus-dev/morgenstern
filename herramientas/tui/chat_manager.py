"""Gestión del chat y sesiones persistentes para la TUI de MORGENSTERN.

Separa la lógica de chat de :class:`MorgensternTUI` manteniendo el historial
en la app para no romper referencias externas.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, cast

from rich.markup import escape
from textual.widgets import RichLog, TabbedContent

from herramientas import paths as paths_mod
from herramientas.services import ContextRetriever, DashboardService, MemoryCompactor
from herramientas.services.budget_guard import BudgetExceededError
from herramientas.tui.widgets.chat_panel import ChatPanel


class ChatManager:
    """Responsable del chat, sesiones y memoria del agente.

    Args:
        app: Instancia de :class:`MorgensternTUI`. El historial de chat se
            lee y escribe directamente sobre ``app.chat_history``.
    """

    def __init__(self, app: Any) -> None:
        self.app = app

    # ── Chat visible ─────────────────────────────────────────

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
        self.app.chat_history.append(entrada)
        log = self.app.query_one("#chat-log", RichLog)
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
        nodo = self.app.active_node
        if not nodo or not nodo.proyecto or not nodo.arco or not nodo.capitulo:
            return None
        sesion = sesion or self.app.chat_session
        if sesion == "default":
            return cast(
                Path,
                (
                    paths_mod.ROOT_DIR
                    / "proyectos"
                    / nodo.proyecto
                    / "arcos"
                    / nodo.arco
                    / "capitulos"
                    / nodo.capitulo
                    / ".agentes"
                    / "sesion_chat.json"
                ),
            )
        return cast(
            Path,
            (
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
            ),
        )

    def _cargar_chat_activo(self) -> None:
        """Carga el historial de chat del capítulo activo si existe."""
        self.app.chat_history.clear()
        self.app.query_one("#chat-log", RichLog).clear()
        ruta = self._ruta_chat_persistente()
        if not ruta or not ruta.exists():
            self._chat(
                "system",
                (
                    f"Sesión '{self.app.chat_session}' lista. "
                    "Selecciona un capítulo y hazme una pregunta."
                ),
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
                json.dumps(self.app.chat_history, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
        except Exception as exc:
            self.app.notify(
                f"No se pudo guardar el chat: {exc}",
                title="Chat",
                severity="warning",
                timeout=4,
            )

    # ── Gestión de sesiones de chat ──────────────────────────

    def _requiere_cap_chat(self) -> bool:
        if not self.app.active_node or not self.app.active_node.capitulo:
            self.app.notify(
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
        self.app.chat_session = nombre
        self.app.chat_history.clear()
        self.app.query_one("#chat-log", RichLog).clear()
        self._chat("system", f"Sesión '{nombre}' iniciada.", guardar=True)
        self.app._actualizar_status_bar()
        self.app.notify(f"Sesión de chat '{nombre}' creada", title="Chat", timeout=4)

    def _chat_listar(self, args: list[str]) -> None:
        del args  # Firma uniforme con el resto de subcomandos.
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
            self.app._log("[yellow]No hay sesiones de chat guardadas.[/yellow]")
            return
        self.app._log(f"[b]Sesiones de chat:[/b] {', '.join(sesiones)}")

    def _chat_cargar(self, args: list[str]) -> None:
        if not args or not self._requiere_cap_chat():
            return
        self.app.chat_session = args[0]
        self._cargar_chat_activo()
        self.app._actualizar_status_bar()
        self.app.notify(f"Sesión '{self.app.chat_session}' cargada", title="Chat", timeout=4)

    def _chat_borrar(self, args: list[str]) -> None:
        if not args or not self._requiere_cap_chat():
            return
        nombre = args[0]
        ruta = self._ruta_chat_persistente(nombre)
        if ruta and ruta.exists():
            ruta.unlink()
            self.app.notify(f"Sesión '{nombre}' eliminada", title="Chat", timeout=4)
            if self.app.chat_session == nombre:
                self.app.chat_session = "default"
                self._cargar_chat_activo()
                self.app._actualizar_status_bar()
        else:
            self.app.notify(f"No existe la sesión '{nombre}'", title="Chat", severity="warning")

    def _chat_renombrar(self, args: list[str]) -> None:
        if len(args) < 2 or not self._requiere_cap_chat():
            return
        viejo, nuevo = args[0], args[1]
        ruta_vieja = self._ruta_chat_persistente(viejo)
        ruta_nueva = self._ruta_chat_persistente(nuevo)
        if not ruta_vieja or not ruta_vieja.exists() or not ruta_nueva:
            self.app.notify(f"No existe la sesión '{viejo}'", title="Chat", severity="warning")
            return
        ruta_nueva.parent.mkdir(parents=True, exist_ok=True)
        ruta_vieja.rename(ruta_nueva)
        if self.app.chat_session == viejo:
            self.app.chat_session = nuevo
            self.app._actualizar_status_bar()
        self.app.notify(f"Sesión renombrada a '{nuevo}'", title="Chat", timeout=4)

    # ── Chat con agente ──────────────────────────────────────

    async def _enviar_chat(self, mensaje: str) -> None:
        """Envía un mensaje al agente usando streaming por defecto."""
        await self._enviar_chat_stream(mensaje)

    async def _enviar_chat_stream(self, mensaje: str) -> None:
        """Chat directo con streaming de tokens y separación de pensamiento."""
        if not mensaje:
            return
        if not self.app.active_project:
            self._chat(
                "agente",
                "Selecciona un proyecto en el explorador para chatear con el agente.",
            )
            return
        if not self.app.llm_client:
            self._chat(
                "agente",
                "El cliente LLM no está disponible. Configura LLM_PROVIDER=mock o una API key.",
            )
            return

        self._chat("user", mensaje)
        tabs = self.app.query_one(TabbedContent)
        tabs.active = "chat-tab"

        # Compactación de memoria si el historial es muy largo.
        await self._compactar_memoria_si_necesario()

        system = self.app._cargar_system_prompt()
        contexto = await self._construir_contexto_chat(mensaje)
        prompt = "\n\n".join([*contexto, f"Usuario: {mensaje}"])
        prompt = self.app._context_shield.proteger_texto(prompt)

        log = self.app.query_one("#chat-log", RichLog)
        prefijo = f"[{self._ahora()}] [bold green]Agente:[/bold green] "
        log.write(prefijo, shrink=True)
        self.app._mostrar_progreso(True)

        respuesta_completa = ""
        pensamiento = ""
        en_pensamiento = False
        try:
            async for token in self.app.llm_client.generate_stream(system, prompt):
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
            self.app.chat_history.append(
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
            self.app.notify(str(exc), title="Budget Guard", severity="error", timeout=10)
        except Exception as exc:
            self._chat("agente", f"Error en streaming: {exc}")
        finally:
            self.app._mostrar_progreso(False)

    def _mostrar_pensamiento_chat(self, pensamiento: str) -> None:
        """Muestra el razonamiento del modelo en un acordeón plegable."""
        try:
            panel = self.app.query_one("#chat-panel", ChatPanel)
            panel.mostrar_pensamiento(pensamiento)
        except Exception as exc:
            self.app._log(f"[yellow]No se pudo mostrar el pensamiento: {exc}[/yellow]")

    def _ahora(self) -> str:
        return time.strftime("%H:%M")

    def _guardar_costes_chat(self, cost: Any) -> None:
        """Persiste los tokens consumidos por el chat en el dashboard."""
        if not self.app.active_project or cost.tokens_total <= 0:
            return
        try:
            dashboard = DashboardService(self.app.active_project)
            dashboard.agregar_coste(
                cost.tokens_entrada,
                cost.tokens_salida,
                cost.dinero_quemado_usd,
            )
        except Exception as exc:
            self.app._log(f"[yellow]No se pudieron guardar costes: {exc}[/yellow]")

    async def _compactar_memoria_si_necesario(self) -> None:
        """Resume el historial de chat si supera el umbral de tokens."""
        nodo = self.app.active_node
        if not nodo or not nodo.arco or not nodo.capitulo:
            return
        compactor = MemoryCompactor(llm_client=self.app.llm_client)
        if not compactor.necesita_compactar(self.app.chat_history):
            return
        try:
            resultado = await compactor.compactar(
                self.app.chat_history,
                proyecto=nodo.proyecto or self.app.active_project or "",
                arco=nodo.arco,
                capitulo=nodo.capitulo,
                sesion=self.app.chat_session,
            )
            self._chat(
                "system",
                f"Memoria compactada ({resultado.mensajes_resumidos} mensajes).",
            )
        except Exception as exc:
            self.app._log(f"[yellow]No se pudo compactar memoria: {exc}[/yellow]")

    async def _construir_contexto_chat(self, mensaje: str) -> list[str]:
        """Devuelve líneas de contexto para el agente multi-step."""
        lineas: list[str] = []
        if self.app.active_project:
            lineas.append(f"Proyecto activo: {self.app.active_project}")
        if self.app.active_node:
            lineas.append(f"Nodo activo: {self.app.active_node.tipo}")
            if self.app.active_node.arco:
                lineas.append(f"Arco: {self.app.active_node.arco}")
            if self.app.active_node.capitulo:
                lineas.append(f"Capítulo: {self.app.active_node.capitulo}")
        lineas.append(f"Modo de vuelo: {self.app.state_machine.modo.name}")

        # Recuperación de contexto relevante del proyecto.
        try:
            recuperador = ContextRetriever(proyecto=self.app.active_project or "")
            recuperados = await recuperador.recuperar(mensaje, top_k=3)
            if recuperados:
                lineas.append("Documentos relevantes del proyecto:")
                for doc in recuperados:
                    lineas.append(f"- {doc.ruta} (score {doc.score})")
                    lineas.append(f"  {doc.fragmento[:300].replace(chr(10), ' ')}")
        except Exception as exc:
            self.app._log(f"[yellow]Recuperación de contexto falló: {exc}[/yellow]")

        return lineas
