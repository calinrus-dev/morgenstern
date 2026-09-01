"""Comandos de estado, dashboard y modelo del CLI de MORGENSTERN."""

from __future__ import annotations

from herramientas.cli_app.commands.base import Command, _require_project
from herramientas.cli_app.session import MorgenSession
from herramientas.cli_app.view import CLIView
from herramientas.services import DashboardService


async def cmd_status(session: MorgenSession, args: list[str], view: CLIView) -> None:
    del args
    if not _require_project(session, view, "status"):
        return
    assert session.active_project is not None
    try:
        dashboard = DashboardService(session.active_project, task_registry=session.task_registry)
        estado = dashboard.estado_proyecto()
        view.print_text(f"Estado del proyecto: {estado['proyecto']}")
        view.print_text(
            f"  Capítulos: {estado['capitulos_con_texto']}/{estado['capitulos_total']} "
            f"({estado['progreso_porcentaje']}%)"
        )
        view.print_text(f"  Palabras totales: {estado['palabras_totales']}")
        view.print_text(f"  Artefactos en staging: {estado['artefactos_en_staging']}")
        view.print_text(
            f"  Tareas aprobadas pendientes: {estado['tareas_pendientes_aprobadas']}"
        )
        view.print_text("Progreso por arco:")
        for arco in estado["detalle_arcos"]:
            view.print_text(
                f"  {arco['nombre']}: {arco['con_texto']}/{arco['total']} "
                f"({arco['progreso']}%) — {arco['palabras']} palabras"
            )
    except Exception as exc:
        view.notify(f"No se pudo generar el estado: {exc}", severity="error")


async def cmd_costes(session: MorgenSession, args: list[str], view: CLIView) -> None:
    del args
    if not _require_project(session, view, "costes"):
        return
    assert session.active_project is not None
    try:
        dashboard = DashboardService(session.active_project)
        costes = dashboard.resumen_costes()
        view.print_text("Costes de producción:")
        view.print_text(f"  Tokens de entrada: {costes.tokens_entrada}")
        view.print_text(f"  Tokens de salida: {costes.tokens_salida}")
        view.print_text(f"  Tokens totales: {costes.tokens_total}")
        view.print_text(f"  Iteraciones LLM: {costes.iteraciones}")
        view.print_text(f"  Dinero quemado (USD): ${costes.dinero_quemado_usd:.4f}")
        if costes.presupuesto_usd:
            pct = costes.porcentaje_presupuesto()
            view.print_text(f"  Presupuesto: ${costes.presupuesto_usd:.2f} ({pct:.1f}% usado)")
    except Exception as exc:
        view.notify(f"No se pudieron cargar costes: {exc}", severity="error")


async def cmd_modelo(session: MorgenSession, args: list[str], view: CLIView) -> None:
    if not args:
        cliente = session.llm_client
        proveedor = getattr(cliente, "proveedor", "ninguno") if cliente else "ninguno"
        modelo = getattr(cliente, "model", "ninguno") if cliente else "ninguno"
        view.log(f"Proveedor LLM: {proveedor} | Modelo: {modelo}")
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
    session.change_llm(proveedor or None, modelo or None)
    cliente = session.llm_client
    proveedor = getattr(cliente, "proveedor", "?") if cliente else "?"
    modelo = getattr(cliente, "model", "?") if cliente else "?"
    view.log_ok(f"LLM cambiado: {proveedor}/{modelo}")


async def cmd_dashboard(session: MorgenSession, args: list[str], view: CLIView) -> None:
    del args
    await cmd_status(session, [], view)
    await cmd_costes(session, [], view)


COMMANDS: list[Command] = [
    Command("status", "dashboard del proyecto activo", cmd_status, requires="proyecto"),
    Command("costes", "costes de producción", cmd_costes, requires="proyecto"),
    Command("modelo", "cambiar proveedor/modelo LLM", cmd_modelo),
    Command("dashboard", "abrir dashboard", cmd_dashboard, requires="proyecto"),
]
