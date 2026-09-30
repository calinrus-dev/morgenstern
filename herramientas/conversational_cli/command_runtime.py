"""Tipos y utilidades compartidas por los comandos del CLI conversacional."""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from rich.console import Console

from herramientas.conversational_cli.input_handler import split_command_args
from herramientas.conversational_cli.renderer import Renderer
from herramientas.conversational_cli.session import ConversationalSession
from herramientas.services.use_cases import UseCaseCallbacks


class NoOpSpinner:
    """Spinner silencioso para entornos donde no se quiere overlay de consola."""

    def start(self) -> None:
        pass

    async def stop(self) -> None:
        pass


@dataclass
class CommandContext:
    """Contexto compartido por todos los handlers de comandos."""

    session: ConversationalSession
    renderer: Renderer
    console: Console
    callbacks: UseCaseCallbacks
    display_hook: Callable[[Any, str], None] | None = None
    open_project_picker: Callable[[], None] | None = None
    open_node_picker: Callable[[], None] | None = None
    open_model_picker: Callable[[], None] | None = None
    open_chat_picker: Callable[[], None] | None = None
    open_settings: Callable[[], None] | None = None
    toggle_explorer: Callable[[], None] | None = None

    def spinner_factory(self, _text: str) -> NoOpSpinner:
        return NoOpSpinner()

    def post(self, renderable: Any, classes: str = "system-msg") -> None:
        """Muestra un renderable en la UI o en la consola fallback."""
        if self.display_hook is not None:
            self.display_hook(renderable, classes)
        else:
            self.console.print(renderable)

    def post_system(self, text: str) -> None:
        """Muestra un mensaje de sistema en el chat."""
        self.post(self.renderer.render_message("system", text), "system-msg")

    def post_error(self, text: str) -> None:
        """Muestra un mensaje de error en el chat."""
        self.post(self.renderer.render_message("error", text), "system-msg")

    def post_success(self, text: str) -> None:
        """Muestra un mensaje de éxito en el chat."""
        self.post(
            self.renderer.render_message("system", f"[green]{text}[/green]"),
            "system-msg",
        )


CommandHandler = Callable[[CommandContext, str], Any]


def fallback_status() -> tuple[bool, str]:
    """Lee el estado del fallback local desde variables de entorno."""
    enabled = os.getenv("LLM_LOCAL_FALLBACK_ENABLED", "").lower() in (
        "true",
        "1",
        "yes",
    )
    provider = os.getenv("LLM_FALLBACK_PROVIDER", "none")
    return enabled, provider


def require_project(ctx: CommandContext) -> str:
    """Devuelve el proyecto activo o produce un error apto para la UI."""
    proyecto = ctx.session.project
    if not proyecto:
        raise ValueError("No hay ningún proyecto activo.")
    return proyecto


def require_leaf(ctx: CommandContext) -> tuple[str, tuple[str, ...]]:
    """Devuelve proyecto y slugs del nivel hoja activo."""
    proyecto = require_project(ctx)
    slugs = ctx.session.slugs
    if not slugs:
        raise ValueError("Se requiere un nivel hoja activo.")
    return proyecto, slugs


def parse_create_args(args: str) -> tuple[str, list[str], dict[str, str]]:
    """Parsea argumentos posicionales y flags ``--clave valor`` de ``/create``."""
    partes = split_command_args(args)
    if not partes:
        return "", [], {}
    sub = partes[0]
    pos: list[str] = []
    flags: dict[str, str] = {}
    i = 1
    while i < len(partes):
        parte = partes[i]
        if parte.startswith("--") and i + 1 < len(partes):
            flags[parte[2:]] = partes[i + 1]
            i += 2
        else:
            pos.append(parte)
            i += 1
    return sub, pos, flags
