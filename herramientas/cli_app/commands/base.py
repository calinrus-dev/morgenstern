"""Base del registro de comandos slash del CLI de MORGENSTERN.

Define el dataclass `Command` y los helpers compartidos por todos los módulos de
comandos. Cada handler recibe (session, args, view) y es asíncrono. La vista
expone log/notify/print_text/print_markdown/spinner.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from types import SimpleNamespace

from prompt_toolkit import PromptSession

from herramientas.cli_app.session import MorgenSession
from herramientas.cli_app.use_cases import UseCaseCallbacks
from herramientas.cli_app.view import CLIView


@dataclass(frozen=True)
class Command:
    """Descriptor de un comando slash."""

    name: str
    description: str
    handler: Callable[[MorgenSession, list[str], CLIView], Awaitable[None]]
    requires: str = "none"
    is_chat: bool = False
    # Opciones estáticas de autocompletado por posición de argumento.
    arg_choices: dict[int, list[str]] | None = None


def _require_project(session: MorgenSession, view: CLIView, action: str) -> bool:
    if not session.active_project:
        view.log_fail(f"/{action} denegado. Selecciona un proyecto con /cd o /init.")
        return False
    return True


def _require_capitulo(
    session: MorgenSession, view: CLIView, action: str
) -> tuple[str, str, str] | None:
    nodo = session.active_node
    if (
        nodo is None
        or getattr(nodo, "proyecto", None) is None
        or getattr(nodo, "arco", None) is None
        or getattr(nodo, "capitulo", None) is None
    ):
        view.log_fail(f"/{action} denegado. Selecciona un capítulo con /find o /cd.")
        return None
    return nodo.proyecto, nodo.arco, nodo.capitulo


def _require_nodo_hoja(
    session: MorgenSession, view: CLIView, action: str
) -> SimpleNamespace | None:
    """Requiere un nodo hoja activo (por ejemplo un capítulo o archivo)."""
    nodo = session.active_node
    if nodo is None or getattr(nodo, "ruta", None) is None:
        view.log_fail(f"/{action} denegado. Selecciona un nodo hoja con /find o /cd.")
        return None
    return nodo


def _make_callbacks(view: CLIView) -> UseCaseCallbacks:
    return UseCaseCallbacks(
        log=lambda msg: view.log(msg),
        phase=lambda fase, total, msg: view.log_phase(fase, total, msg),
        ok=lambda msg: view.log_ok(msg),
        fail=lambda msg: view.log_fail(msg),
    )


async def _prompt_async(message: str) -> str:
    """Prompt secundario no bloqueante con prompt_toolkit."""
    prompt_session: PromptSession[str] = PromptSession(message)
    try:
        return str(await prompt_session.prompt_async())
    except (EOFError, KeyboardInterrupt):
        return ""
