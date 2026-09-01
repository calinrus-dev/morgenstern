"""Comandos de estado efímero de la sesión conversacional."""

from __future__ import annotations

from herramientas.conversational_cli.command_runtime import CommandContext
from herramientas.conversational_cli.input_handler import split_command_args
from herramientas.conversational_cli.models import TodoItem


def cmd_goal(ctx: CommandContext, args: str) -> None:
    """Establece o borra el objetivo de sesión."""
    goal = args.strip()
    ctx.session.set_goal(goal or None)
    if goal:
        ctx.post_system(f"Objetivo de sesión: {goal}")
    else:
        ctx.post_system("Objetivo de sesión borrado.")


def cmd_auto(ctx: CommandContext, _args: str) -> None:
    """Activa o desactiva el modo automático."""
    ctx.session.set_auto_mode(not ctx.session.auto_mode)
    estado = "activado" if ctx.session.auto_mode else "desactivado"
    ctx.post_system(f"Modo automático {estado}.")


def cmd_todo(ctx: CommandContext, args: str) -> None:
    """Gestiona las tareas personales de la sesión."""
    partes = split_command_args(args)
    if not partes or partes[0] == "list":
        items = ctx.session.todo_items
        if not items:
            ctx.post_system("No hay tareas pendientes.")
            return
        lineas = []
        for item in items:
            icon = {"active": "▶", "done": "✓", "failed": "✗"}.get(
                item.status.value, "○"
            )
            lineas.append(f"{icon} [{item.status.value}] {item.text}")
        ctx.post_system("\n".join(lineas))
        return

    accion = partes[0]
    if accion == "add" and len(partes) > 1:
        texto = " ".join(partes[1:])
        item_id = f"todo-{len(ctx.session.todo_items) + 1}"
        ctx.session.add_todo(TodoItem(id=item_id, text=texto))
        ctx.post_system(f"Tarea añadida: {texto}")
        return

    if accion in {"done", "fail", "remove"} and len(partes) > 1:
        item_id = partes[1]
        target = ctx.session.find_todo(item_id)
        if target is None:
            ctx.post_error(f"Tarea no encontrada: {item_id}")
            return
        if accion == "done":
            target.mark_done()
            ctx.post_system(f"Tarea completada: {target.text}")
        elif accion == "fail":
            target.mark_failed()
            ctx.post_system(f"Tarea marcada como fallida: {target.text}")
        else:
            ctx.session.todo_items = [
                item for item in ctx.session.todo_items if item.id != item_id
            ]
            ctx.post_system(f"Tarea eliminada: {target.text}")
        return

    if accion == "clear":
        ctx.session.clear_todos()
        ctx.post_system("Tareas limpiadas.")
        return

    ctx.post_error(
        "Uso: /todo [list|add <texto>|done <id>|fail <id>|remove <id>|clear]"
    )
