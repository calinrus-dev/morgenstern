"""Comandos del sistema y utilidades generales del CLI de MORGENSTERN."""

from __future__ import annotations

import contextlib
import os
import platform
import subprocess
from pathlib import Path

from prompt_toolkit.application import get_app

from herramientas import paths as paths_mod  # noqa: F401
from herramientas.cli_app.commands.base import Command, _prompt_async
from herramientas.cli_app.commands.utils import _cargar_system_prompt, _ruta_system_prompt
from herramientas.cli_app.session import MorgenSession
from herramientas.cli_app.view import CLIView


async def cmd_help(session: MorgenSession, args: list[str], view: CLIView) -> None:
    del session, args
    ruta = Path(__file__).resolve().parent.parent / "help.md"
    if ruta.exists():
        view.print_markdown(ruta.read_text(encoding="utf-8"))
    else:
        view.print_text(
            "Comandos: /help /guia /info /status /costes /modelo /config /pricing "
            "/proveedores /init /arco /capitulo /personaje /find /resumen "
            "/personajes /mundo /redactar /auditar /validar /compilar /audio "
            "/video /exportar /inyectar /chat /stream /sesiones /artefactos "
            "/aceptar /denegar /modificar /revert /plan /auto /stop /clear "
            "/reload /guardar /compactar /limpiar_chat /tema /prueba /system "
            "/dashboard /exit"
        )


async def cmd_guia(session: MorgenSession, args: list[str], view: CLIView) -> None:
    del session, args
    view.print_text("🚀 Guía rápida de MORGENSTERN")
    view.print_text("")
    view.print_text("1. Crea una IP: /init mi_obra --nombre 'Mi Obra'")
    view.print_text("2. Crea un arco: /arco mi_obra genesis 'El Génesis'")
    view.print_text(
        "3. Crea un capítulo: /capitulo mi_obra 001_genesis despertar 'El Despertar'"
    )
    view.print_text("4. Escribe en el archivo borrador.md del capítulo")
    view.print_text("5. Redacta: selecciona el capítulo y escribe /redactar")
    view.print_text("6. Valida: /validar")
    view.print_text("7. Compila: /compilar")
    view.print_text("")
    view.print_text("Usa /help para la lista completa.")


async def cmd_info(session: MorgenSession, args: list[str], view: CLIView) -> None:
    del args
    from herramientas import __version__

    nodo = getattr(session.active_node, "tipo", "ninguno") if session.active_node else "ninguno"
    view.print_text(f"MORGENSTERN Factoría v{__version__} — CLI interactivo")
    view.print_text(f"Versión: {__version__}")
    view.print_text(f"Python: {platform.python_version()}")
    view.print_text(f"Sistema: {platform.system()} {platform.release()}")
    view.print_text(f"Proveedor LLM: {os.getenv('LLM_PROVIDER', 'no configurado')}")
    view.print_text(f"Modelo: {os.getenv('LLM_MODEL', 'predeterminado')}")
    view.print_text(f"Proyecto activo: {session.active_project or 'ninguno'}")
    view.print_text(f"Nodo activo: {nodo}")
    view.print_text(f"Modo de vuelo: {session.state_machine.modo.name}")


async def cmd_config(session: MorgenSession, args: list[str], view: CLIView) -> None:
    del session, args
    vars_relevantes = [
        "LLM_PROVIDER",
        "LLM_MODEL",
        "LLM_TEMPERATURE",
        "LLM_MAX_TOKENS",
        "CONTEXT_TOKEN_BUDGET",
        "MORGENSTERN_ROOT",
        "LLM_LOCAL_FALLBACK_ENABLED",
        "LLM_FALLBACK_PROVIDER",
        "MORGENSTERN_USE_PATCH_AGENT",
        "MORGENSTERN_USE_CANON_GUARD",
        "MORGENSTERN_USE_MULTI_AGENT_AUDIT",
        "MORGENSTERN_USE_SQLITE_VEC",
    ]
    view.print_text("Configuración de entorno:")
    for var in vars_relevantes:
        valor = os.getenv(var, "<no configurado>")
        if "KEY" in var:
            valor = "***" if valor else "<no configurado>"
        view.print_text(f"  {var}={valor}")


async def cmd_clear(session: MorgenSession, args: list[str], view: CLIView) -> None:
    del session, args
    view.clear()


async def cmd_reload(session: MorgenSession, args: list[str], view: CLIView) -> None:
    del args
    view.log("Explorador recargado (modo inline no usa árbol persistente).")


async def cmd_prueba(session: MorgenSession, args: list[str], view: CLIView) -> None:
    del args
    view.log("Iniciando demo de integración con Kimi...", style="yellow")
    from herramientas.services.demo_tester import ejecutar_demo_completo

    exito, mensaje = await ejecutar_demo_completo(on_log_fn=lambda msg: view.log(msg))
    if exito:
        view.log_ok(f"Prueba superada con éxito: {mensaje}")
    else:
        view.log_fail(f"Fallo en la prueba: {mensaje}")


async def cmd_system(session: MorgenSession, args: list[str], view: CLIView) -> None:
    del args
    proyecto = session.active_project
    ruta = _ruta_system_prompt(proyecto)
    _cargar_system_prompt(session)
    view.print_text(f"Editando system prompt: {ruta}")

    editor = os.getenv("EDITOR")
    if editor:
        try:
            subprocess.run([editor, str(ruta)], check=True)  # noqa: S603
            view.notify(f"System prompt guardado ({'proyecto' if proyecto else 'global'})")
            return
        except Exception as exc:
            view.notify(f"No se pudo abrir el editor: {exc}", severity="warning")

    view.print_text("Pega el nuevo contenido y pulsa Ctrl+D (o Ctrl+Z en Windows) para guardar:")
    lineas: list[str] = []
    try:
        while True:
            linea = await _prompt_async("")
            lineas.append(linea)
    except EOFError:
        pass
    texto = "\n".join(lineas)
    if not texto.strip():
        view.notify("El system prompt no puede estar vacío", severity="warning")
        return
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(texto, encoding="utf-8")
    view.notify(f"System prompt guardado ({'proyecto' if proyecto else 'global'})")


async def cmd_exit(session: MorgenSession, args: list[str], view: CLIView) -> None:
    del args, view
    session._running = False
    with contextlib.suppress(Exception):
        get_app().exit()


COMMANDS: list[Command] = [
    Command("help", "ayuda de comandos", cmd_help),
    Command("guia", "guía rápida de primeros pasos", cmd_guia),
    Command("info", "versión y estado del sistema", cmd_info),
    Command("config", "mostrar configuración de entorno", cmd_config),
    Command("clear", "limpiar consola", cmd_clear),
    Command("reload", "recargar explorador", cmd_reload),
    Command("prueba", "demo de integración con Kimi", cmd_prueba),
    Command("system", "editar system prompt", cmd_system),
    Command("exit", "salir", cmd_exit),
    Command("quit", "salir", cmd_exit),
]
