"""Comandos de navegación y gestión de proyectos del CLI de MORGENSTERN."""

from __future__ import annotations

import contextlib
from types import SimpleNamespace

from herramientas import paths as paths_mod
from herramientas.cli_app.commands.base import Command, _require_project
from herramientas.cli_app.session import MorgenSession
from herramientas.cli_app.view import CLIView
from herramientas.services import ApplicationService, cargar_esquema_proyecto


async def cmd_init(session: MorgenSession, args: list[str], view: CLIView) -> None:
    try:
        slug = args[0]
    except IndexError:
        view.log("Uso: /init <slug> [--nombre N]")
        return
    nombre = None
    if "--nombre" in args:
        idx = args.index("--nombre")
        with contextlib.suppress(IndexError):
            nombre = args[idx + 1]
    try:
        ruta = ApplicationService.crear_proyecto(slug=slug, nombre=nombre or slug)
        view.notify(f"Proyecto creado: {ruta.name}")
        session.set_active_project(slug)
    except Exception as exc:
        view.notify(f"Error creando proyecto: {exc}", severity="error")


async def cmd_arco(session: MorgenSession, args: list[str], view: CLIView) -> None:
    if len(args) < 3:
        view.log("Uso: /arco <proyecto> <slug> <titulo>")
        return
    proyecto, slug, titulo = args[0], args[1], " ".join(args[2:])
    try:
        ruta = ApplicationService(proyecto).crear_arco(slug=slug, titulo=titulo)
        view.notify(f"Arco creado: {ruta.name}")
    except Exception as exc:
        view.notify(f"Error creando arco: {exc}", severity="error")


async def cmd_capitulo(session: MorgenSession, args: list[str], view: CLIView) -> None:
    if len(args) < 4:
        view.log("Uso: /capitulo <proyecto> <arco> <slug> <titulo>")
        return
    proyecto, arco, slug = args[0], args[1], args[2]
    titulo = " ".join(args[3:])
    try:
        ruta = ApplicationService(proyecto).crear_capitulo(
            arco=arco, slug=slug, titulo=titulo
        )
        view.notify(f"Capítulo creado: {ruta.name}")
    except Exception as exc:
        view.notify(f"Error creando capítulo: {exc}", severity="error")


async def cmd_personaje(session: MorgenSession, args: list[str], view: CLIView) -> None:
    if len(args) < 2:
        view.log("Uso: /personaje <proyecto> <nombre> [--rol R]")
        return
    proyecto = args[0]
    nombre = " ".join(args[1:])
    rol = "secundario"
    if "--rol" in args:
        idx = args.index("--rol")
        with contextlib.suppress(IndexError):
            rol = args[idx + 1]
            nombre = " ".join(args[1:idx])
    try:
        ruta = ApplicationService(proyecto).crear_personaje(nombre=nombre, rol=rol)
        view.notify(f"Personaje creado: {ruta.name}")
    except Exception as exc:
        view.notify(f"Error creando personaje: {exc}", severity="error")


async def cmd_find(session: MorgenSession, args: list[str], view: CLIView) -> None:
    if not args:
        view.notify("Uso: /find <patrón>", severity="warning")
        return
    patron = " ".join(args).lower()
    proyectos = ApplicationService.listar_proyectos()
    root_dir = paths_mod.ROOT_DIR
    for proyecto in proyectos:
        if patron in proyecto.name.lower():
            session.set_active_project(proyecto.name)
            view.notify(f"Proyecto activo: {proyecto.name}")
            return
        schema = cargar_esquema_proyecto(proyecto.name, root_dir=root_dir)
        for ruta_nivel, slugs in paths_mod.iter_niveles_hoja_con_slugs(
            proyecto.name, root_dir=root_dir
        ):
            if not slugs:
                continue
            if patron in ruta_nivel.name.lower():
                tipo = schema.nivel_hoja().slug
                session.set_active_node(
                    SimpleNamespace(
                        tipo=tipo,
                        proyecto=proyecto.name,
                        arco=slugs[0] if len(slugs) >= 1 else None,
                        capitulo=slugs[1] if len(slugs) >= 2 else None,
                        slugs=slugs,
                        schema=schema.slug,
                        ruta=ruta_nivel,
                    )
                )
                view.notify(f"Nivel activo: {proyecto.name}/{'/'.join(slugs)}")
                return
    view.notify(f"No se encontró '{patron}'", severity="warning")


async def cmd_cd(session: MorgenSession, args: list[str], view: CLIView) -> None:
    if not args:
        view.print_text("Uso: /cd <proyecto> [slug...]")
        return
    proyecto = args[0]
    slugs = args[1:]
    schema = cargar_esquema_proyecto(proyecto, root_dir=paths_mod.ROOT_DIR)
    if slugs:
        if len(slugs) > len(schema.niveles):
            view.notify(
                f"El esquema '{schema.slug}' admite hasta {len(schema.niveles)} niveles.",
                severity="warning",
            )
            return
        tipo = schema.niveles[len(slugs) - 1].slug if slugs else "obra"
        ruta = schema.ruta_nivel(proyecto, *slugs, root_dir=paths_mod.ROOT_DIR)
    else:
        tipo = "obra"
        ruta = paths_mod.ruta_proyecto(proyecto)
    nodo = SimpleNamespace(
        tipo=tipo,
        proyecto=proyecto,
        arco=slugs[0] if len(slugs) >= 1 else None,
        capitulo=slugs[1] if len(slugs) >= 2 else None,
        slugs=slugs,
        schema=schema.slug,
        ruta=ruta,
    )
    session.set_active_node(nodo)
    view.notify(f"Contexto activo: {'/'.join([proyecto, *slugs])}")


async def cmd_personajes(session: MorgenSession, args: list[str], view: CLIView) -> None:
    del args
    if not _require_project(session, view, "personajes"):
        return
    assert session.active_project is not None
    ruta = paths_mod.ROOT_DIR / "proyectos" / session.active_project / "personajes"
    if not ruta.exists():
        view.log("No hay carpeta de personajes.")
        return
    nombres = sorted(p.name for p in ruta.iterdir() if p.is_dir())
    view.print_text("Personajes:")
    for nombre in nombres:
        view.print_text(f"- {nombre}")
    if not nombres:
        view.print_text("_Sin personajes_")


async def cmd_mundo(session: MorgenSession, args: list[str], view: CLIView) -> None:
    del args
    if not _require_project(session, view, "mundo"):
        return
    assert session.active_project is not None
    ruta = paths_mod.ROOT_DIR / "proyectos" / session.active_project / "mundo"
    if not ruta.exists():
        view.log("No hay carpeta de mundo.")
        return
    archivos = sorted(ruta.rglob("*.md"))
    view.print_text("Mundo y Configuración:")
    for archivo in archivos:
        view.print_text(f"- {archivo.relative_to(ruta)}")


COMMANDS: list[Command] = [
    Command("init", "crear proyecto", cmd_init),
    Command("arco", "crear arco narrativo", cmd_arco),
    Command("capitulo", "crear capítulo", cmd_capitulo),
    Command("personaje", "crear personaje", cmd_personaje),
    Command("find", "buscar nodo en el proyecto", cmd_find),
    Command("cd", "cambiar contexto activo", cmd_cd),
    Command("personajes", "listar personajes", cmd_personajes, requires="proyecto"),
    Command("mundo", "listar archivos de mundo", cmd_mundo, requires="proyecto"),
]
