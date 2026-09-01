"""Ejecución de la herramienta `plan`."""

from __future__ import annotations

from typing import Any

from herramientas.services.task_registry import TaskRegistry
from herramientas.services.tooling.errors import ToolRegistryError
from herramientas.utils.validation import validar_slug


def _validar_slugs(slugs: tuple[str, ...]) -> None:
    """Rechaza slugs inseguros (path traversal) antes de usarlos."""
    for slug in slugs:
        if not slug:
            continue
        try:
            validar_slug(slug)
        except ValueError as exc:
            raise ToolRegistryError(str(exc)) from exc


def tool_plan(
    accion: str,
    parametros: dict[str, Any],
    proyecto: str,
    task_registry: TaskRegistry,
) -> str:
    """Manipula el registro de tareas según la acción solicitada.

    Args:
        accion: Una de 'agregar', 'aprobar', 'rechazar', 'limpiar'.
        parametros: Parámetros específicos de la acción.
        proyecto: Slug del proyecto activo (default para agregar).
        task_registry: Registro de tareas inyectado.

    Returns:
        Mensaje descriptivo del resultado.
    """
    accion = accion.lower()

    def _extraer_slugs() -> tuple[str, ...]:
        if "slugs" in parametros:
            return tuple(parametros["slugs"])
        return (
            parametros.get("arco", ""),
            parametros.get("capitulo", ""),
        )

    if accion in {"crear", "agregar"}:
        slugs = _extraer_slugs()
        _validar_slugs(slugs)
        proyecto_tarea = parametros.get("proyecto", proyecto)
        try:
            validar_slug(proyecto_tarea, "proyecto")
        except ValueError as exc:
            raise ToolRegistryError(str(exc)) from exc
        tarea = task_registry.agregar(
            proyecto_tarea,
            *slugs,
            modo=parametros.get("modo", "escritura"),
            descripcion=parametros.get("descripcion", ""),
            prioridad=int(parametros.get("prioridad", 0)),
        )
        return f"Tarea agregada: {tarea.id}"

    if accion == "listar":
        tareas = task_registry.listar()
        if not tareas:
            return "No hay tareas registradas."
        lineas = [f"Tareas registradas ({len(tareas)}):"]
        for t in tareas:
            lineas.append(
                f"- {t.id} [{t.status.value}] prioridad={t.prioridad} "
                f"modo={t.modo} slugs={t.slugs}"
            )
        return "\n".join(lineas)

    if accion in {"completar", "aprobar"}:
        task_id = parametros.get("task_id", "")
        if accion == "completar":
            task_registry.marcar_completada(task_id)
            return f"Tarea completada: {task_id}"
        task_registry.aprobar(task_id)
        return f"Tarea aprobada: {task_id}"

    if accion == "rechazar":
        task_id = parametros.get("task_id", "")
        task_registry.rechazar(task_id)
        return f"Tarea rechazada: {task_id}"

    if accion == "limpiar":
        task_registry.limpiar()
        return "Registro de tareas limpiado."

    raise ToolRegistryError(f"Acción de plan desconocida: '{accion}'.")
