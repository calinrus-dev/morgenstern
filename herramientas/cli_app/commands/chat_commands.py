"""Comandos de chat, sesiones y memoria del CLI de MORGENSTERN."""

from __future__ import annotations

from pathlib import Path

from herramientas.cli_app.chat import enviar_chat_stream, gestionar_chat
from herramientas.cli_app.commands.base import Command, _prompt_async
from herramientas.cli_app.session import MorgenSession
from herramientas.cli_app.view import CLIView
from herramientas.services import MemoryCompactor


async def cmd_chat(session: MorgenSession, args: list[str], view: CLIView) -> None:
    if not args:
        view.notify(
            "Uso: /chat <mensaje> o /chat listar/nuevo/cargar/borrar/renombrar",
            severity="warning",
        )
        return
    sub = args[0].lower()
    if sub in {"nuevo", "listar", "cargar", "borrar", "renombrar"}:
        await gestionar_chat(session, view, sub, args[1:])
    else:
        await enviar_chat_stream(session, " ".join(args), view)


async def cmd_stream(session: MorgenSession, args: list[str], view: CLIView) -> None:
    if not args:
        view.notify("Uso: /stream <mensaje>", severity="warning")
        return
    await enviar_chat_stream(session, " ".join(args), view)


async def cmd_sesiones(session: MorgenSession, args: list[str], view: CLIView) -> None:
    del args
    await gestionar_chat(session, view, "listar", [])


async def cmd_adjuntar(session: MorgenSession, args: list[str], view: CLIView) -> None:
    del args
    ruta_str = await _prompt_async("Ruta del archivo a adjuntar: ")
    ruta_str = ruta_str.strip()
    if not ruta_str:
        return
    ruta = Path(ruta_str)
    if not ruta.exists():
        view.notify(f"No existe: {ruta}", severity="error")
        return
    try:
        contenido = ruta.read_text(encoding="utf-8")
        session.archivo_adjunto = str(ruta), contenido
        view.notify(f"Adjunto: {ruta.name}")
    except Exception as exc:
        view.notify(f"No se pudo adjuntar: {exc}", severity="error")


async def cmd_guardar(session: MorgenSession, args: list[str], view: CLIView) -> None:
    del args
    session.save_chat()
    view.notify("Chat guardado")


async def cmd_compactar(session: MorgenSession, args: list[str], view: CLIView) -> None:
    del args
    nodo = session.active_node
    proyecto = getattr(nodo, "proyecto", None) if nodo else None
    if not proyecto:
        view.notify("Selecciona un proyecto.", severity="warning")
        return
    nodo = session.active_node
    arco = getattr(nodo, "arco", None) if nodo else None
    capitulo = getattr(nodo, "capitulo", None) if nodo else None
    if not arco or not capitulo:
        view.notify("Selecciona un capítulo para compactar.", severity="warning")
        return
    compactor = MemoryCompactor(llm_client=session.llm_client)
    try:
        resultado = await compactor.compactar(
            session.chat_history,
            proyecto=proyecto,
            arco=arco,
            capitulo=capitulo,
            sesion=session.chat_session,
        )
        if resultado.resumen:
            view.log_ok(
                f"Memoria compactada: {resultado.mensajes_resumidos} mensajes resumidos"
            )
    except Exception as exc:
        view.notify(f"No se pudo compactar: {exc}", severity="error")


async def cmd_limpiar_chat(session: MorgenSession, args: list[str], view: CLIView) -> None:
    del args
    session.chat_history.clear()
    view.notify("Historial de chat vaciado")


async def cmd_historial(session: MorgenSession, args: list[str], view: CLIView) -> None:
    """Muestra el historial de chat de la sesión actual."""
    del args
    if not session.chat_history:
        view.print_text("El historial está vacío.")
        return
    lineas: list[str] = []
    for idx, msg in enumerate(session.chat_history, start=1):
        rol = msg.get("role") or msg.get("rol", "system")
        contenido = msg.get("content") or msg.get("mensaje", "")
        lineas.append(f"{idx}. **{rol}**: {contenido}")
    view.print_markdown("\n\n".join(lineas))


COMMANDS: list[Command] = [
    Command(
        "chat",
        "enviar mensaje o gestionar sesiones",
        cmd_chat,
        is_chat=True,
        arg_choices={0: ["nuevo", "listar", "cargar", "borrar", "renombrar"]},
    ),
    Command("stream", "chat con streaming", cmd_stream, is_chat=True),
    Command("sesiones", "cambiar sesión de chat", cmd_sesiones),
    Command("adjuntar", "adjuntar archivo al chat", cmd_adjuntar),
    Command("guardar", "guardar chat activo", cmd_guardar),
    Command("compactar", "compactar memoria del chat", cmd_compactar),
    Command("limpiar_chat", "vaciar historial visible", cmd_limpiar_chat),
    Command("historial", "mostrar historial de chat", cmd_historial),
]
