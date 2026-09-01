"""Paquete de comandos slash del CLI de MORGENSTERN.

Recopila los comandos registrados por cada módulo de dominio y expone la API
pública estable: COMMAND_REGISTRY, COMMANDS, dispatch_command, get_command,
Command y todos los handlers individuales.
"""

from __future__ import annotations

# Módulos de comandos por dominio. Cada uno expone una lista `COMMANDS`.
from herramientas.cli_app.commands import (
    artifact_commands,
    autopilot_commands,
    chapter_commands,
    chat_commands,
    export_commands,
    lore_commands,
    meta_commands,
    project_commands,
    status_commands,
    system_commands,
)
from herramientas.cli_app.commands.artifact_commands import (
    cmd_aceptar,
    cmd_artefactos,
    cmd_denegar,
    cmd_diffs,
    cmd_modificar,
    cmd_preview,
    cmd_revert,
)
from herramientas.cli_app.commands.autopilot_commands import (
    cmd_auto,
    cmd_autopilot,
    cmd_autopilot_continue,
    cmd_autopilot_status,
    cmd_autopilot_stop,
    cmd_plan,
    cmd_stop,
)
from herramientas.cli_app.commands.base import (
    Command,
    _make_callbacks,
    _prompt_async,
    _require_capitulo,
    _require_nodo_hoja,
    _require_project,
)
from herramientas.cli_app.commands.chapter_commands import (
    cmd_auditar,
    cmd_inyectar,
    cmd_redactar,
    cmd_resumen,
    cmd_validar,
)
from herramientas.cli_app.commands.chat_commands import (
    cmd_adjuntar,
    cmd_chat,
    cmd_compactar,
    cmd_guardar,
    cmd_historial,
    cmd_limpiar_chat,
    cmd_sesiones,
    cmd_stream,
)
from herramientas.cli_app.commands.export_commands import (
    cmd_audio,
    cmd_compilar,
    cmd_exportar,
    cmd_video,
)
from herramientas.cli_app.commands.lore_commands import cmd_contexto, cmd_lore
from herramientas.cli_app.commands.meta_commands import (
    cmd_palancas,
    cmd_pricing,
    cmd_proveedores,
    cmd_telemetry,
    cmd_tema,
)
from herramientas.cli_app.commands.project_commands import (
    cmd_arco,
    cmd_capitulo,
    cmd_cd,
    cmd_find,
    cmd_init,
    cmd_mundo,
    cmd_personaje,
    cmd_personajes,
)
from herramientas.cli_app.commands.status_commands import (
    cmd_costes,
    cmd_dashboard,
    cmd_modelo,
    cmd_status,
)
from herramientas.cli_app.commands.system_commands import (
    cmd_clear,
    cmd_config,
    cmd_exit,
    cmd_guia,
    cmd_help,
    cmd_info,
    cmd_prueba,
    cmd_reload,
    cmd_system,
)
from herramientas.cli_app.commands.utils import _cargar_system_prompt, _ruta_system_prompt
from herramientas.cli_app.session import MorgenSession
from herramientas.cli_app.view import CLIView


def _build_registry() -> dict[str, Command]:
    modules = [
        system_commands,
        status_commands,
        meta_commands,
        lore_commands,
        project_commands,
        chapter_commands,
        artifact_commands,
        chat_commands,
        export_commands,
        autopilot_commands,
    ]
    registry: dict[str, Command] = {}
    for module in modules:
        for cmd in getattr(module, "COMMANDS", []):
            registry[cmd.name] = cmd
    return registry


COMMAND_REGISTRY: dict[str, Command] = _build_registry()
# Alias histórico usado por app.py y tests.
COMMANDS = COMMAND_REGISTRY


def get_command(name: str) -> Command | None:
    return COMMAND_REGISTRY.get(name)


async def dispatch_command(
    name: str, session: MorgenSession, args: list[str], view: CLIView
) -> None:
    cmd = get_command(name)
    if cmd is None:
        view.log_fail(f"Comando desconocido: /{name}")
        return
    await cmd.handler(session, args, view)


__all__ = [
    "COMMANDS",
    "COMMAND_REGISTRY",
    "Command",
    "dispatch_command",
    "get_command",
    "_cargar_system_prompt",
    "_make_callbacks",
    "_prompt_async",
    "_require_capitulo",
    "_require_nodo_hoja",
    "_require_project",
    "_ruta_system_prompt",
    # Handlers individuales
    "cmd_aceptar",
    "cmd_adjuntar",
    "cmd_arco",
    "cmd_artefactos",
    "cmd_audio",
    "cmd_auto",
    "cmd_autopilot",
    "cmd_autopilot_continue",
    "cmd_autopilot_status",
    "cmd_autopilot_stop",
    "cmd_auditar",
    "cmd_capitulo",
    "cmd_cd",
    "cmd_chat",
    "cmd_clear",
    "cmd_compactar",
    "cmd_compilar",
    "cmd_config",
    "cmd_contexto",
    "cmd_costes",
    "cmd_dashboard",
    "cmd_denegar",
    "cmd_diffs",
    "cmd_exit",
    "cmd_exportar",
    "cmd_find",
    "cmd_guardar",
    "cmd_guia",
    "cmd_help",
    "cmd_historial",
    "cmd_info",
    "cmd_init",
    "cmd_inyectar",
    "cmd_limpiar_chat",
    "cmd_lore",
    "cmd_modelo",
    "cmd_modificar",
    "cmd_mundo",
    "cmd_palancas",
    "cmd_personaje",
    "cmd_personajes",
    "cmd_plan",
    "cmd_preview",
    "cmd_pricing",
    "cmd_prueba",
    "cmd_proveedores",
    "cmd_redactar",
    "cmd_reload",
    "cmd_resumen",
    "cmd_revert",
    "cmd_sesiones",
    "cmd_status",
    "cmd_stop",
    "cmd_stream",
    "cmd_system",
    "cmd_telemetry",
    "cmd_tema",
    "cmd_validar",
    "cmd_video",
]
