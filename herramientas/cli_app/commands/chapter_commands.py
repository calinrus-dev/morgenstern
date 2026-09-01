"""Comandos de producción a nivel de capítulo del CLI de MORGENSTERN."""

from __future__ import annotations

from herramientas import paths as paths_mod
from herramientas.cli_app import use_cases
from herramientas.cli_app.commands.base import Command, _make_callbacks, _require_capitulo
from herramientas.cli_app.session import MorgenSession
from herramientas.cli_app.view import CLIView
from herramientas.services import cargar_esquema_proyecto


async def cmd_resumen(session: MorgenSession, args: list[str], view: CLIView) -> None:
    del args
    nodo = session.active_node
    if not nodo or not getattr(nodo, "proyecto", None):
        view.notify("Selecciona un proyecto, arco o capítulo.", severity="warning")
        return
    proyecto = nodo.proyecto
    slugs = tuple(
        getattr(nodo, "slugs", None)
        or (
            (nodo.arco, nodo.capitulo)
            if getattr(nodo, "arco", None) and getattr(nodo, "capitulo", None)
            else (nodo.arco,) if getattr(nodo, "arco", None) else ()
        )
    )
    schema = cargar_esquema_proyecto(proyecto, root_dir=paths_mod.ROOT_DIR)
    base = paths_mod.ROOT_DIR / "proyectos" / proyecto
    if slugs and len(slugs) == len(schema.niveles):
        nivel = schema.nivel_hoja()
        ruta = (
            paths_mod.ruta_nivel_hoja(proyecto, *slugs, root_dir=paths_mod.ROOT_DIR)
            / f"resumen_{nivel.slug}.md"
        )
    elif slugs:
        nivel = schema.niveles[len(slugs) - 1]
        ruta = (
            schema.ruta_nivel(proyecto, *slugs, root_dir=paths_mod.ROOT_DIR)
            / f"resumen_{nivel.slug}.md"
        )
    else:
        ruta = base / "config_proyecto.md"
    if ruta.exists():
        view.print_markdown(ruta.read_text(encoding="utf-8"))
    else:
        view.notify(f"No existe: {ruta}", severity="warning")


async def cmd_redactar(session: MorgenSession, args: list[str], view: CLIView) -> None:
    del args
    scope = _require_capitulo(session, view, "redactar")
    if scope is None:
        return
    await use_cases.redactar_capitulo(session, _make_callbacks(view), view.spinner)


async def cmd_auditar(session: MorgenSession, args: list[str], view: CLIView) -> None:
    del args
    scope = _require_capitulo(session, view, "auditar")
    if scope is None:
        return
    texto = await use_cases.auditar_capitulo(session, _make_callbacks(view), view.spinner)
    view.print_markdown(texto)


async def cmd_validar(session: MorgenSession, args: list[str], view: CLIView) -> None:
    del args
    scope = _require_capitulo(session, view, "validar")
    if scope is None:
        return
    await use_cases.validar_capitulo(session, _make_callbacks(view), view.spinner)


async def cmd_inyectar(session: MorgenSession, args: list[str], view: CLIView) -> None:
    scope = _require_capitulo(session, view, "inyectar")
    if scope is None:
        return
    if not args:
        view.notify("Uso: /inyectar <feedback de cambios>", severity="warning")
        return
    feedback = " ".join(args)
    await use_cases.inyectar_cambios(
        session, _make_callbacks(view), view.spinner, feedback=feedback
    )


COMMANDS: list[Command] = [
    Command("resumen", "mostrar resumen del nodo activo", cmd_resumen),
    Command(
        "redactar", "generar borrador del capítulo activo", cmd_redactar, requires="capitulo"
    ),
    Command("auditar", "auditar capítulo activo", cmd_auditar, requires="capitulo"),
    Command("validar", "validar capítulo activo", cmd_validar, requires="capitulo"),
    Command("inyectar", "aplicar cambios del cliente", cmd_inyectar, requires="capitulo"),
]
