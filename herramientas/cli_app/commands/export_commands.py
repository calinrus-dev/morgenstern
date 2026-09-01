"""Comandos de exportación y renderizado del CLI de MORGENSTERN."""

from __future__ import annotations

from herramientas.cli_app import use_cases
from herramientas.cli_app.commands.base import Command, _make_callbacks, _require_project
from herramientas.cli_app.session import MorgenSession
from herramientas.cli_app.view import CLIView


async def cmd_compilar(session: MorgenSession, args: list[str], view: CLIView) -> None:
    del args
    if not _require_project(session, view, "compilar"):
        return
    await use_cases.compilar_proyecto(session, _make_callbacks(view), view.spinner)


async def cmd_audio(session: MorgenSession, args: list[str], view: CLIView) -> None:
    del args
    if not _require_project(session, view, "audio"):
        return
    view.notify("Renderizando audio en segundo plano...")
    await use_cases.renderizar_audio(session, _make_callbacks(view), view.spinner)


async def cmd_video(session: MorgenSession, args: list[str], view: CLIView) -> None:
    del args
    if not _require_project(session, view, "video"):
        return
    view.notify("Renderizando vídeo en segundo plano...")
    await use_cases.renderizar_video(session, _make_callbacks(view), view.spinner)


async def cmd_exportar(session: MorgenSession, args: list[str], view: CLIView) -> None:
    if not _require_project(session, view, "exportar"):
        return

    alcances = {"capitulo", "capítulo", "arco", "obra"}
    formatos = {"epub", "md", "markdown"}

    alcance: str | None = None
    formato: str = "epub"

    for token in args:
        token_l = token.lower()
        if token_l in alcances and alcance is None:
            alcance = token_l
        elif token_l in formatos:
            formato = token_l

    nodo = session.active_node
    if alcance is None:
        tipo_nodo = getattr(nodo, "tipo", "obra") if nodo else "obra"
        if tipo_nodo in {"capitulo", "version", "archivo"}:
            alcance = "capitulo"
        elif tipo_nodo == "arco":
            alcance = "arco"
        else:
            alcance = "obra"

    arco = getattr(nodo, "arco", None) if nodo else None
    capitulo = getattr(nodo, "capitulo", None) if nodo else None

    callbacks = _make_callbacks(view)
    if alcance in {"capitulo", "capítulo"}:
        if not arco or not capitulo:
            view.notify("Selecciona un capítulo para exportarlo.", severity="warning")
            return
        await use_cases.exportar_capitulo(session, callbacks, view.spinner, formato)
    elif alcance == "arco":
        if not arco:
            view.notify("Selecciona un arco para exportarlo.", severity="warning")
            return
        await use_cases.exportar_arco(session, callbacks, view.spinner, formato)
    else:
        await use_cases.exportar_obra(session, callbacks, view.spinner, formato)


COMMANDS: list[Command] = [
    Command("compilar", "compilar proyecto a EPUB", cmd_compilar, requires="proyecto"),
    Command("audio", "renderizar audiolibro", cmd_audio, requires="proyecto"),
    Command("video", "renderizar vídeo", cmd_video, requires="proyecto"),
    Command(
        "exportar",
        "exportar capítulo/arco/obra",
        cmd_exportar,
        requires="proyecto",
        arg_choices={
            0: ["capitulo", "capítulo", "arco", "obra"],
            1: ["epub", "md", "markdown"],
        },
    ),
]
