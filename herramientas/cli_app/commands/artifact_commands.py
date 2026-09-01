"""Comandos de gestión de artefactos y confirmaciones del CLI de MORGENSTERN."""

from __future__ import annotations

from pathlib import Path

from herramientas import paths as paths_mod
from herramientas.cli_app import use_cases
from herramientas.cli_app.commands.base import Command, _make_callbacks, _require_project
from herramientas.cli_app.session import MorgenSession
from herramientas.cli_app.view import CLIView
from herramientas.services import ArtifactService, FlightMode, StructureService

_STRUCTURE_TOOLS = {"init_project", "create_arc", "create_chapter", "create_character"}


async def cmd_artefactos(session: MorgenSession, args: list[str], view: CLIView) -> None:
    del args
    if not _require_project(session, view, "artefactos"):
        return
    assert session.active_project is not None
    servicio = ArtifactService(session.active_project)
    artefactos = servicio.listar_artefactos()
    if not artefactos:
        view.log("No hay artefactos en staging.")
        return
    view.print_text("Artefactos en staging:")
    for art in artefactos:
        view.print_text(f"- {art.task_id} ({art.tipo}) {art.arco}/{art.capitulo}")


async def cmd_aceptar(session: MorgenSession, args: list[str], view: CLIView) -> None:
    pending = session.pending_confirmation or {}
    tool_name = pending.get("tool_name", "")
    task_id = args[0] if args else pending.get("task_id", "")
    if not task_id:
        view.notify("Uso: /aceptar <task_id>", severity="warning")
        return
    if tool_name != "init_project" and not _require_project(session, view, "aceptar"):
        return
    try:
        if tool_name == "create_artifact" or not tool_name:
            assert session.active_project is not None
            servicio = ArtifactService(session.active_project)
            ruta = servicio.aplicar(task_id)
            view.log_ok(f"Aplicado: {ruta.name}")
        elif tool_name == "init_project":
            confirm_args = pending.get("arguments", {})
            slug = confirm_args.get("slug", task_id)
            ruta = StructureService().init_project(**confirm_args)
            session.set_active_project(slug)
            view.log_ok(f"Proyecto creado: {ruta.name}")
        elif tool_name == "create_arc":
            confirm_args = pending.get("arguments", {})
            assert session.active_project is not None
            proyecto = session.active_project
            ruta = StructureService(proyecto).create_arc(proyecto, **confirm_args)
            view.log_ok(f"Arco creado: {ruta.name}")
        elif tool_name == "create_chapter":
            confirm_args = pending.get("arguments", {})
            assert session.active_project is not None
            proyecto = session.active_project
            ruta = StructureService(proyecto).create_chapter(proyecto, **confirm_args)
            view.log_ok(f"Capítulo creado: {ruta.name}")
        elif tool_name == "create_character":
            confirm_args = pending.get("arguments", {})
            assert session.active_project is not None
            proyecto = session.active_project
            ruta = StructureService(proyecto).create_character(proyecto, **confirm_args)
            view.log_ok(f"Personaje creado: {ruta.name}")
        elif tool_name == "create_container":
            confirm_args = pending.get("arguments", {})
            assert session.active_project is not None
            proyecto = session.active_project
            from herramientas import bricks

            ruta = bricks.crear_nivel(
                proyecto,
                *confirm_args.get("ruta_padre", []),
                slug=confirm_args.get("slug"),
                titulo=confirm_args.get("titulo"),
            )
            view.log_ok(f"Contenedor creado: {ruta.name}")
        elif tool_name == "autopilot":
            confirm_args = pending.get("arguments", {})
            plan = confirm_args.get("plan", [])
            objetivo = confirm_args.get("objetivo", "")
            await use_cases.ejecutar_autopilot_plan(
                session, _make_callbacks(view), view.spinner, plan, objetivo
            )
            view.log_ok(f"Plan autopilot ejecutado: {objetivo}")
        else:
            view.log_fail(f"Confirmación desconocida: {tool_name}")
            return
        session.pending_confirmation = None
        if session.state_machine.es(FlightMode.WAITING_HUMAN):
            session.state_machine.transicionar(FlightMode.MANUAL)
    except Exception as exc:
        view.log_fail(f"No se pudo aplicar: {exc}")


async def cmd_denegar(session: MorgenSession, args: list[str], view: CLIView) -> None:
    pending = session.pending_confirmation or {}
    tool_name = pending.get("tool_name", "")
    task_id = args[0] if args else pending.get("task_id", "")
    if not task_id:
        view.notify("Uso: /denegar <task_id>", severity="warning")
        return
    if tool_name not in _STRUCTURE_TOOLS and not _require_project(session, view, "denegar"):
        return
    try:
        if tool_name == "create_artifact" or not tool_name:
            assert session.active_project is not None
            servicio = ArtifactService(session.active_project)
            servicio.rechazar(task_id)
        session.pending_confirmation = None
        if session.state_machine.es(FlightMode.WAITING_HUMAN):
            session.state_machine.transicionar(FlightMode.MANUAL)
        view.log(f"'{task_id}' rechazado", style="yellow")
    except Exception as exc:
        view.log_fail(f"No se pudo rechazar: {exc}")


async def cmd_modificar(session: MorgenSession, args: list[str], view: CLIView) -> None:
    pending = session.pending_confirmation or {}
    tool_name = pending.get("tool_name", "")
    if len(args) >= 2:
        task_id = args[0]
        feedback = " ".join(args[1:])
    elif pending:
        task_id = pending.get("task_id", "")
        feedback = " ".join(args)
    else:
        view.notify("Uso: /modificar <task_id> <feedback>", severity="warning")
        return
    if not task_id:
        view.notify("Uso: /modificar <task_id> <feedback>", severity="warning")
        return
    if tool_name in _STRUCTURE_TOOLS:
        view.notify(
            "No se puede modificar directamente una operación estructural. "
            "Usa /denegar y vuelve a solicitarla con los cambios.",
            severity="warning",
        )
        return
    if not _require_project(session, view, "modificar"):
        return
    assert session.active_project is not None
    try:
        servicio = ArtifactService(session.active_project)
        servicio.modificar(task_id, feedback)
        view.notify(f"Feedback guardado para '{task_id}'")
    except Exception as exc:
        view.notify(f"No se pudo modificar: {exc}", severity="error")


async def cmd_revert(session: MorgenSession, args: list[str], view: CLIView) -> None:
    if not args:
        view.notify("Uso: /revert <task_id>", severity="warning")
        return
    if not _require_project(session, view, "revert"):
        return
    assert session.active_project is not None
    task_id = args[0]
    try:
        servicio = ArtifactService(session.active_project)
        ruta = servicio.revertir(task_id)
        session.task_registry.marcar_fallida(task_id)
        view.log_ok(f"Revertido {task_id} → {ruta}")
    except Exception as exc:
        view.notify(f"No se pudo revertir: {exc}", severity="error")


async def cmd_preview(session: MorgenSession, args: list[str], view: CLIView) -> None:
    """Muestra el preview de la confirmación pendiente o del nodo activo."""
    del args
    pending = session.pending_confirmation
    if pending:
        preview = pending.get("preview", "")
        view.print_text(preview or "No hay preview disponible.")
        return
    nodo = session.active_node
    if nodo is None:
        view.notify("No hay confirmación pendiente ni nodo activo.", severity="warning")
        return
    proyecto = getattr(nodo, "proyecto", None)
    ruta = getattr(nodo, "ruta", None)
    if ruta and Path(ruta).exists():
        borrador = Path(ruta) / "borrador.md"
        if borrador.exists():
            view.print_markdown(borrador.read_text(encoding="utf-8"))
            return
    view.print_text(f"Nodo activo: {getattr(nodo, 'tipo', 'desconocido')} en {proyecto}")


async def cmd_diffs(session: MorgenSession, args: list[str], view: CLIView) -> None:
    """Lista los diffs pendientes del proyecto activo."""
    del args
    if not _require_project(session, view, "diffs"):
        return
    assert session.active_project is not None
    proyecto = session.active_project
    ruta_diffs = paths_mod.ruta_memoria(proyecto) / "pending_diffs"
    if not ruta_diffs.exists():
        view.print_text("No hay diffs pendientes.")
        return
    diffs = sorted(ruta_diffs.glob("*.diff"))
    if not diffs:
        view.print_text("No hay diffs pendientes.")
        return
    view.print_text("Diffs pendientes:")
    for diff in diffs:
        view.print_text(f"- {diff.name}")


COMMANDS: list[Command] = [
    Command(
        "artefactos", "listar artefactos en staging", cmd_artefactos, requires="proyecto"
    ),
    Command("aceptar", "confirmar cambio pendiente", cmd_aceptar, requires="none"),
    Command("denegar", "rechazar cambio pendiente", cmd_denegar, requires="none"),
    Command("modificar", "feedback para refinar artefacto", cmd_modificar, requires="none"),
    Command("revert", "deshacer aplicación de artefacto", cmd_revert, requires="proyecto"),
    Command("preview", "mostrar preview pendiente o del nodo", cmd_preview),
    Command("diffs", "listar diffs pendientes", cmd_diffs, requires="proyecto"),
]
