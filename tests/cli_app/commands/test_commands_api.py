"""Tests de API pública del paquete de comandos."""

from __future__ import annotations

import herramientas.cli_app.commands as commands_pkg
from herramientas.cli_app.commands import (
    COMMAND_REGISTRY,
    COMMANDS,
    Command,
    get_command,
)

EXPECTED_COMMANDS = {
    "help",
    "info",
    "config",
    "init",
    "cd",
    "find",
    "redactar",
    "auditar",
    "validar",
    "compilar",
    "exportar",
    "audio",
    "video",
    "plan",
    "auto",
    "autopilot",
    "autopilot_status",
    "autopilot_continue",
    "stop",
    "chat",
    "stream",
    "guardar",
    "compactar",
    "limpiar_chat",
    "system",
    "aceptar",
    "denegar",
    "modificar",
    "revert",
    "preview",
    "diffs",
    "historial",
    "contexto",
    "lore",
    "tema",
    "pricing",
    "proveedores",
    "telemetry",
    "clear",
    "prueba",
    "exit",
}


def test_command_registry_exportado() -> None:
    assert isinstance(COMMAND_REGISTRY, dict)
    assert len(COMMAND_REGISTRY) >= len(EXPECTED_COMMANDS)


def test_commands_alias() -> None:
    assert COMMANDS is COMMAND_REGISTRY


def test_command_registry_contiene_principales() -> None:
    for name in EXPECTED_COMMANDS:
        assert name in COMMAND_REGISTRY, f"Falta comando /{name}"


def test_get_command_devuelve_command() -> None:
    cmd = get_command("help")
    assert cmd is not None
    assert isinstance(cmd, Command)
    assert cmd.name == "help"


def test_get_command_desconocido_devuelve_none() -> None:
    assert get_command("no_existe") is None


def test_todos_los_comandos_tienen_handler_y_descripcion() -> None:
    for name, cmd in COMMAND_REGISTRY.items():
        assert cmd.name == name
        assert cmd.description
        assert callable(cmd.handler)





def test_modulo_commands_reexporta_api() -> None:
    """commands.py sigue siendo la puerta de entrada histórica."""
    from herramientas.cli_app import commands

    assert hasattr(commands, "COMMANDS")
    assert hasattr(commands, "COMMAND_REGISTRY")
    assert hasattr(commands, "Command")
    assert hasattr(commands, "dispatch_command")
    assert hasattr(commands, "get_command")
    assert commands.COMMANDS is commands_pkg.COMMAND_REGISTRY


def test_modulo_commands_reexporta_handlers() -> None:
    from herramientas.cli_app import commands

    assert callable(commands.cmd_help)
    assert callable(commands.cmd_redactar)
    assert callable(commands.cmd_autopilot)
    assert callable(commands.cmd_aceptar)


def test_modulo_commands_reexporta_helpers() -> None:
    from herramientas.cli_app import commands

    assert callable(commands._require_project)
    assert callable(commands._require_capitulo)
    assert callable(commands._make_callbacks)
    assert callable(commands._prompt_async)
    assert callable(commands._cargar_system_prompt)
    assert callable(commands._ruta_system_prompt)
