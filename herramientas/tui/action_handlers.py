"""Controladores de acciones de teclado para la TUI de MORGENSTERN.

Separa las acciones declaradas en los BINDINGS de Textual de la aplicación
principal. Cada handler recibe la app a través de ``self.app`` y delega en
ella para cualquier interacción con la UI o el estado.
"""

from __future__ import annotations

import asyncio
from typing import Any

from textual.widgets import Input, TabbedContent


class ActionHandlers:
    """Handlers para acciones de teclado de la TUI.

    Args:
        app: Instancia de :class:`MorgensternTUI` a la que se delegan las
            interacciones visuales y de estado.
    """

    def __init__(self, app: Any) -> None:
        self.app = app

    def action_focus_command(self) -> None:
        """Foca el input de comandos."""
        self.app.query_one("#command-input", Input).focus()

    def action_tab(self, tab_id: str) -> None:
        """Cambia la pestaña activa del TabbedContent."""
        tabs = self.app.query_one(TabbedContent)
        mapping = {
            "explorador": "explorador-tab",
            "consola": "consola-tab",
            "chat": "chat-tab",
        }
        tabs.active = mapping.get(tab_id, tab_id)

    def action_redactar(self) -> None:
        """Orquesta el capítulo activo."""
        scope = self.app._requiere_capitulo("redactar")
        if scope is None:
            return
        proyecto, arco, capitulo = scope
        self.app._log(f"Lanzando orquestador para {proyecto}/{arco}/{capitulo}...")
        task = self.app._redactar_capitulo(proyecto, arco, capitulo)
        asyncio.create_task(self.app._tarea_con_progreso(task))

    def action_auditar(self) -> None:
        """Audita el capítulo activo."""
        scope = self.app._requiere_capitulo("auditar")
        if scope is None:
            return
        proyecto, arco, capitulo = scope
        task = self.app._auditar_capitulo(proyecto, arco, capitulo)
        asyncio.create_task(self.app._tarea_con_progreso(task))

    def action_validar(self) -> None:
        """Valida el capítulo activo."""
        scope = self.app._requiere_capitulo("validar")
        if scope is None:
            return
        proyecto, arco, capitulo = scope
        task = self.app._validar_capitulo(proyecto, arco, capitulo)
        asyncio.create_task(self.app._tarea_con_progreso(task))

    def action_compilar(self) -> None:
        """Compila el proyecto activo a EPUB."""
        if not self.app._requiere_proyecto("compilar"):
            return
        proyecto = self.app.active_project
        if proyecto is None:
            return
        task = self.app._compilar_proyecto(proyecto)
        asyncio.create_task(self.app._tarea_con_progreso(task))

    def action_audio(self) -> None:
        """Renderiza audio del proyecto activo."""
        if not self.app._requiere_proyecto("audio"):
            return
        proyecto = self.app.active_project
        if proyecto is None:
            return
        self.app.notify("Renderizando audio en segundo plano...", title="Audio", timeout=4)
        asyncio.create_task(self.app._renderizar_audio(proyecto))

    def action_video(self) -> None:
        """Renderiza video del proyecto activo."""
        if not self.app._requiere_proyecto("video"):
            return
        proyecto = self.app.active_project
        if proyecto is None:
            return
        self.app.notify("Renderizando video en segundo plano...", title="Video", timeout=4)
        asyncio.create_task(self.app._renderizar_video(proyecto))

    def action_exportar(self) -> None:
        """Exporta los entregables del proyecto activo."""
        if not self.app._requiere_proyecto("exportar"):
            return
        proyecto = self.app.active_project
        if proyecto is None:
            return
        self.app.notify(
            "Exportando entregables (EPUB + audio + vídeo)...",
            title="Exportar",
            timeout=4,
        )
        asyncio.create_task(self.app._exportar_entregables(proyecto))

    def action_inyectar(self) -> None:
        """Aplica cambios del cliente al capítulo activo."""
        scope = self.app._requiere_capitulo("inyectar")
        if scope is None:
            return
        proyecto, arco, capitulo = scope
        task = self.app._inyectar_cambios(proyecto, arco, capitulo)
        asyncio.create_task(self.app._tarea_con_progreso(task))
