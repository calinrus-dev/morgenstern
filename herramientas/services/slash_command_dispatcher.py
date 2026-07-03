"""Despachador de comandos slash para la TUI de MORGENSTERN.

Este módulo no depende de Textual; únicamente asume que el objeto anfitrión que
se le pasa dispone de métodos con la firma ``_cmd_<nombre>(self, args: list[str])``
y un método ``_log(self, mensaje: str)`` para registrar mensajes en la consola.
"""

from __future__ import annotations

import inspect
import shlex
from collections.abc import Callable
from typing import Any

SlashHandler = Callable[[list[str]], Any]


class SlashCommandDispatcher:
    """Registra y despacha comandos slash de forma dinámica.

    Al inicializarse, inspecciona el objeto anfitrión y registra todos los
    métodos cuyo nombre coincida con ``_cmd_<nombre>`` como handlers del
    comando ``/<nombre>``. El parseo de la línea de comandos utiliza
    :func:`shlex.split` para respetar comillas, espacios y escapes.
    """

    def __init__(self, host: Any) -> None:
        """Crea el dispatcher y registra los handlers del objeto anfitrión.

        Args:
            host: Objeto que contiene los métodos ``_cmd_*`` y un método
                ``_log`` para registrar mensajes.
        """
        self._host = host
        self._handlers: dict[str, SlashHandler] = {}
        self._register_handlers()

    def _register_handlers(self) -> None:
        """Descubre y registra automáticamente los métodos ``_cmd_*`` del host."""
        for name in dir(self._host):
            if not name.startswith("_cmd_"):
                continue
            command_name = name[len("_cmd_") :]
            method = getattr(self._host, name, None)
            if inspect.ismethod(method):
                self._handlers[command_name] = method

    def dispatch(self, command: str) -> Any:
        """Parsea y despacha un comando slash.

        Registra la invocación mediante ``host._log`` y, si el comando no está
        registrado, muestra un mensaje de error sin propagar una excepción.
        Cualquier error producido *dentro* del handler se propaga para mantener
        la visibilidad en los logs de la aplicación.

        Args:
            command: Línea completa introducida por el usuario, comenzando por
                ``/``. Ejemplo: ``/find patrón``.

        Returns:
            El valor de retorno del handler invocado, o ``None`` si la línea
            está vacía o el comando no existe.
        """
        self._host._log(f"[bold]>{command}[/bold]")
        parts = shlex.split(command[1:])
        if not parts:
            return None
        action = parts[0].lower()
        args = parts[1:]
        handler = self._handlers.get(action)
        if handler is None:
            self._host._log(f"[red]Comando desconocido: {action}. Usa /help.[/red]")
            return None
        return handler(args)

    def commands(self) -> list[str]:
        """Devuelve la lista de comandos registrados, ordenados alfabéticamente."""
        return sorted(self._handlers.keys())
