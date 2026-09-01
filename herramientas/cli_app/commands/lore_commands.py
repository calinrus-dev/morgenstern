"""Comandos de contexto y lore del CLI de MORGENSTERN."""

from __future__ import annotations

from herramientas.cli_app.commands.base import Command, _require_project
from herramientas.cli_app.commands.utils import _cargar_system_prompt
from herramientas.cli_app.session import MorgenSession
from herramientas.cli_app.view import CLIView
from herramientas.services import ContextRetriever


async def cmd_contexto(session: MorgenSession, args: list[str], view: CLIView) -> None:
    """Muestra el contexto que se inyecta al LLM (system prompt + esquema)."""
    del args
    view.print_text("System prompt:")
    view.print_text(_cargar_system_prompt(session))
    if session.active_project and session.llm_client:
        from herramientas.services import ToolRegistry

        tool_registry = ToolRegistry(
            proyecto=session.active_project,
            task_registry=session.task_registry,
        )
        view.print_text("\nEsquema de herramientas:")
        view.print_text(tool_registry.renderizar_esquema())


async def cmd_lore(session: MorgenSession, args: list[str], view: CLIView) -> None:
    """Busca lore relevante en el proyecto activo."""
    if not _require_project(session, view, "lore"):
        return
    query = " ".join(args)
    if not query:
        view.notify("Uso: /lore <consulta>", severity="warning")
        return
    proyecto = session.active_project or ""
    retriever = ContextRetriever(proyecto)
    try:
        resultados = await retriever.recuperar(query, top_k=5)
    except Exception as exc:
        view.log_fail(f"No se pudo recuperar lore: {exc}")
        return
    if not resultados:
        view.print_text("No se encontró lore relevante.")
        return
    view.print_text("Lore relevante:")
    for r in resultados:
        view.print_text(f"- {r.titulo} ({r.ruta}): {r.fragmento[:200]}...")


COMMANDS: list[Command] = [
    Command("contexto", "mostrar contexto inyectado al LLM", cmd_contexto),
    Command("lore", "buscar lore relevante", cmd_lore, requires="proyecto"),
]
