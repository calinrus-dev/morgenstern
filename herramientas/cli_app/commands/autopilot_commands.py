"""Comandos de autopilot y planificación del CLI de MORGENSTERN."""

from __future__ import annotations

from herramientas import paths as paths_mod
from herramientas.cli_app import use_cases
from herramientas.cli_app.commands.base import Command, _make_callbacks, _require_project
from herramientas.cli_app.session import MorgenSession
from herramientas.cli_app.view import CLIView
from herramientas.services import ApplicationService, FlightMode


async def cmd_plan(session: MorgenSession, args: list[str], view: CLIView) -> None:
    if not _require_project(session, view, "plan"):
        return
    forzar = "--force" in args
    if forzar:
        args = [a for a in args if a != "--force"]
    descripcion = " ".join(args) or "Producir capítulos pendientes"
    tareas_existentes = session.task_registry.listar()
    if tareas_existentes and not forzar:
        view.notify(
            f"/plan reemplazará {len(tareas_existentes)} tarea(s) existentes. "
            "Usa /plan --force para confirmar.",
            severity="warning",
        )
        return
    session.task_registry.limpiar()
    assert session.active_project is not None
    root_dir = paths_mod.ROOT_DIR
    for _ruta_nivel, slugs in paths_mod.iter_niveles_hoja_con_slugs(
        session.active_project, root_dir=root_dir
    ):
        if not slugs:
            continue
        session.task_registry.agregar(
            session.active_project,
            *slugs,
            modo="escritura",
            descripcion=descripcion,
        )
    session.state_machine.transicionar(FlightMode.PLANNING)
    tareas = session.task_registry.listar()
    if not tareas:
        view.print_markdown(
            "### 📋 Lista de Tareas\n\n"
            "*No hay tareas registradas en este proyecto.*"
        )
    else:
        lineas = [
            "### 📋 Plan de Trabajo (To-Do List)",
            "",
            "| ID | Estado | Ámbito | Descripción |",
            "| :--- | :---: | :--- | :--- |"
        ]
        status_map = {
            "pending": "🟡 `[ ]` Pendiente",
            "approved": "🟢 `[✓]` Aprobado",
            "running": "🔵 `[/]` En curso",
            "completed": "✨ `[x]` Completado",
            "failed": "🔴 `[!]` Fallido",
            "rejected": "❌ `[✗]` Rechazado",
        }
        for t in tareas:
            st = status_map.get(t.status.value, f"`{t.status.value}`")
            desc = t.descripcion or "(sin descripción)"
            ambito = "/".join(t.slugs) if t.slugs else f"{t.arco}/{t.capitulo}"
            lineas.append(f"| `{t.id}` | {st} | `{ambito}` | {desc} |")
        view.print_markdown("\n".join(lineas))
    view.notify("Modo planificador activado. Marca las tareas a ejecutar.")


async def cmd_auto(session: MorgenSession, args: list[str], view: CLIView) -> None:
    del args
    if session.state_machine.es(FlightMode.AUTO_RUNNING):
        view.notify("El piloto automático ya está activo.", severity="warning")
        return
    if not _require_project(session, view, "auto"):
        return
    session.state_machine.transicionar(FlightMode.AUTO_RUNNING)
    view.notify("Piloto automático activado.")
    await use_cases.ejecutar_autopilot(session, _make_callbacks(view), view.spinner)


async def cmd_stop(session: MorgenSession, args: list[str], view: CLIView) -> None:
    del args
    session.pending_confirmation = None
    session.state_machine.transicionar(FlightMode.AUTO_HALTED)
    view.notify("Piloto automático detenido y confirmación pendiente descartada.")


async def cmd_autopilot(session: MorgenSession, args: list[str], view: CLIView) -> None:
    if not args:
        view.notify("Uso: /autopilot <objetivo de producción>", severity="warning")
        return
    if not _require_project(session, view, "autopilot"):
        return
    assert session.active_project is not None
    objetivo = " ".join(args)
    try:
        app = ApplicationService(session.active_project, llm_client=session.llm_client)
        plan = await app.planificar_autopilot(objetivo)
        if not plan:
            view.notify("No se generaron tareas para ese objetivo.", severity="warning")
            return
        lineas = ["Plan propuesto:"]
        for idx, tarea in enumerate(plan, start=1):
            ambito = (
                "/".join(tarea.get("slugs", []))
                or f"{tarea.get('arco')}/{tarea.get('capitulo')}"
            )
            lineas.append(
                f"{idx}. {ambito}: "
                f"{tarea.get('descripcion', 'Producir')}"
            )
        view.print_text("\n".join(lineas))
        session.pending_confirmation = {
            "tool_name": "autopilot",
            "task_id": "autopilot",
            "preview": "\n".join(lineas),
            "arguments": {"objetivo": objetivo, "plan": plan},
        }
        session.state_machine.transicionar(FlightMode.WAITING_HUMAN)
        view.print_text("Usa /aceptar para ejecutar el plan o /denegar para cancelar.")
    except Exception as exc:
        view.log_fail(f"No se pudo planificar: {exc}")


async def cmd_autopilot_stop(session: MorgenSession, args: list[str], view: CLIView) -> None:
    del args
    session.state_machine.transicionar(FlightMode.AUTO_HALTED)
    view.notify("Piloto automático detenido.")


async def cmd_autopilot_status(session: MorgenSession, args: list[str], view: CLIView) -> None:
    del args
    if not _require_project(session, view, "autopilot_status"):
        return
    modo = session.state_machine.modo.name
    tareas = session.task_registry.pendientes_aprobadas()
    view.print_text(f"Estado autopilot: {modo}")
    view.print_text(f"Tareas aprobadas pendientes: {len(tareas)}")
    for tarea in tareas[:10]:
        ambito = "/".join(tarea.slugs) if tarea.slugs else f"{tarea.arco}/{tarea.capitulo}"
        view.print_text(f"  - {tarea.id}: {ambito}")


async def cmd_autopilot_continue(session: MorgenSession, args: list[str], view: CLIView) -> None:
    del args
    if not _require_project(session, view, "autopilot_continue"):
        return
    if session.state_machine.es(FlightMode.AUTO_RUNNING):
        view.notify("El piloto automático ya está activo.", severity="warning")
        return
    session.state_machine.transicionar(FlightMode.AUTO_RUNNING)
    view.notify("Reanudando piloto automático...")
    await use_cases.ejecutar_autopilot(session, _make_callbacks(view), view.spinner)


COMMANDS: list[Command] = [
    Command("plan", "modo planificador", cmd_plan, requires="proyecto"),
    Command("auto", "ejecutar tareas aprobadas", cmd_auto, requires="proyecto"),
    Command(
        "autopilot",
        "planificar y ejecutar objetivo de producción",
        cmd_autopilot,
        requires="proyecto",
    ),
    Command("autopilot_stop", "detener piloto automático", cmd_autopilot_stop),
    Command(
        "autopilot_status",
        "estado del piloto automático",
        cmd_autopilot_status,
        requires="proyecto",
    ),
    Command(
        "autopilot_continue",
        "reanudar piloto automático",
        cmd_autopilot_continue,
        requires="proyecto",
    ),
    Command("stop", "detener piloto automático", cmd_stop),
]
