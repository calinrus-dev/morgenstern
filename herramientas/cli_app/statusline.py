"""Statusline inferior para el CLI full-screen de MORGENSTERN."""

from __future__ import annotations

import asyncio
import logging
import subprocess
import time
from pathlib import Path

from prompt_toolkit.formatted_text import HTML
from prompt_toolkit.layout import VSplit, Window, WindowAlign
from prompt_toolkit.layout.controls import FormattedTextControl

from herramientas import paths as paths_mod
from herramientas.cli_app.session import MorgenSession
from herramientas.cli_app.theme import theme
from herramientas.services import FlightMode

logger = logging.getLogger("morgenstern.cli_app.statusline")

GIT_STATUS_TTL_SECONDS = 5.0


def _safe_cwd() -> str:
    """Devuelve el cwd truncado de forma segura."""
    cwd = Path.cwd()
    home = Path.home()
    try:
        rel = cwd.relative_to(home)
        display = f"~/{rel}"
    except ValueError:
        display = str(cwd)
    if len(display) > 40:
        display = "..." + display[-37:]
    return display


def _git_status(cwd: Path | None = None) -> tuple[str | None, int, int]:
    """Devuelve (rama, adiciones, borrados) o (None, 0, 0)."""
    try:
        result = subprocess.run(
            ["git", "status", "--porcelain=v1", "--branch"],
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
            cwd=cwd,
        )
    except Exception as exc:
        logger.debug("No se pudo ejecutar git status: %s", exc)
        return None, 0, 0
    if result.returncode != 0:
        return None, 0, 0

    branch: str | None = None
    added = 0
    deleted = 0
    for line in result.stdout.splitlines():
        if line.startswith("## "):
            rest = line[3:]
            branch = rest.split("...", 1)[0]
            continue
        if not line:
            continue
        status = line[:2]
        if status in {"A ", " A", "MM", "M ", " M"}:
            added += 1
        elif status in {"D ", " D"}:
            deleted += 1
        elif status == "??":
            added += 1
    return branch, added, deleted


class _GitStatusCache:
    """Caché con TTL del estado git para no bloquear el render loop.

    Con un loop asyncio activo devuelve el último valor cacheado y programa
    el refresco en background; sin loop degrada a un cálculo síncrono como
    mucho una vez por TTL. El render nunca lanza subprocess síncronamente
    más allá de ese mínimo.
    """

    def __init__(self, ttl: float = GIT_STATUS_TTL_SECONDS) -> None:
        self.ttl = ttl
        self._entradas: dict[str | None, tuple[str | None, int, int]] = {}
        self._ultimo_refresh: dict[str | None, float] = {}
        self._pendientes: set[str | None] = set()
        # Referencias fuertes a las tareas de refresco para que el GC no las cancele.
        self._tareas: set[asyncio.Task[None]] = set()

    def obtener(self, cwd: Path | None = None) -> tuple[str | None, int, int]:
        """Devuelve el estado git cacheado y programa el refresco si caducó."""
        key = str(cwd) if cwd is not None else None
        ahora = time.monotonic()
        if ahora - self._ultimo_refresh.get(key, 0.0) < self.ttl:
            return self._entradas.get(key, (None, 0, 0))
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = None
        if loop is None:
            # Sin loop activo: refresco síncrono limitado por el TTL.
            valor = _git_status(cwd)
            self._entradas[key] = valor
            self._ultimo_refresh[key] = ahora
            return valor
        if key not in self._pendientes:
            self._pendientes.add(key)
            self._ultimo_refresh[key] = ahora
            tarea = loop.create_task(self._refrescar(key, cwd))
            self._tareas.add(tarea)
            tarea.add_done_callback(self._tareas.discard)
        return self._entradas.get(key, (None, 0, 0))

    async def _refrescar(self, key: str | None, cwd: Path | None) -> None:
        try:
            self._entradas[key] = await asyncio.to_thread(_git_status, cwd)
        except Exception as exc:
            logger.debug("No se pudo refrescar el estado git: %s", exc)
        finally:
            self._pendientes.discard(key)


_GIT_CACHE = _GitStatusCache()


def _format_tokens(n: int) -> str:
    """Formatea conteos de tokens en k/M."""
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 1_000:
        return f"{n / 1_000:.0f}k"
    return str(n)


def _format_mode_badge(modo: FlightMode) -> HTML:
    """Devuelve el badge del modo de vuelo."""
    modo_map = {
        FlightMode.MANUAL: ("MANUAL", theme("accent_amber")),
        FlightMode.PLANNING: ("PLAN", theme("accent_orange")),
        FlightMode.AUTO_RUNNING: ("AUTO", theme("accent_green")),
        FlightMode.AUTO_HALTED: ("HALTED", theme("accent_red")),
        FlightMode.WAITING_HUMAN: ("WAIT", theme("accent_cyan")),
    }
    label, bg = modo_map.get(modo, ("MANUAL", theme("accent_amber")))
    fg = theme("bg_base")
    return HTML(
        f'<span style="bg:{bg} fg:{fg} bold"> [ {label} ] </span>'
    )


def _format_git_text(branch: str | None, added: int, deleted: int) -> HTML:
    """Devuelve la representación HTML del estado git."""
    if branch is None:
        return HTML(f'<span style="fg:{theme("fg_dim")}">no git</span>')
    text = f'<span style="fg:{theme("accent_blue")}">{branch}</span>'
    if added or deleted:
        text += (
            f'[<span style="fg:{theme("accent_green")}">+{added}</span>'
            f'<span style="fg:{theme("accent_red")}">-{deleted}</span>]'
        )
    return HTML(text)


def _format_context_text(session: MorgenSession) -> HTML:
    """Devuelve el texto de uso de contexto."""
    tokens = 0
    umbral = 0
    if session.context_shield:
        tokens = session.context_shield.tokens_usados(session.chat_history)
        umbral = session.context_shield.umbral
    used_color = theme("fg_secondary")
    if umbral and tokens / umbral > 0.85:
        used_color = theme("accent_red")
    return HTML(
        f'<span style="fg:{theme("fg_secondary")}">ctx </span>'
        f'<span style="fg:{used_color}">{_format_tokens(tokens)}</span>'
        f'<span style="fg:{theme("fg_dim")}">/{_format_tokens(umbral)}</span>'
    )


def _left_section(session: MorgenSession) -> HTML:
    """Grupo izquierdo: modo + modelo."""
    cliente = session.llm_client
    if cliente is None:
        model_text = "no model"
    else:
        prov = getattr(cliente, "proveedor", "?")
        model = getattr(cliente, "model", "?")
        model_text = f"{prov}/{model}"
    return HTML(
        f'{_format_mode_badge(session.state_machine.modo)} '
        f'<span style="fg:{theme("fg_secondary")}">{model_text}</span>'
    )


def _center_section(session: MorgenSession) -> HTML:
    """Grupo central: cwd + git."""
    cwd = _safe_cwd()
    git_cwd: Path | None = (
        paths_mod.ruta_proyecto(session.active_project)
        if session.active_project
        else None
    )
    branch, added, deleted = _GIT_CACHE.obtener(git_cwd)
    git_text = _format_git_text(branch, added, deleted)
    return HTML(
        f'<span style="fg:{theme("fg_secondary")}">{cwd}</span>  {git_text}'
    )


def _right_section(session: MorgenSession) -> HTML:
    """Grupo derecho: palancas + contexto."""
    parts = []
    if session.active_project:
        parts.append(
            f'<span style="fg:{theme("accent_purple")}">⚒ R·E·A·P·L·V</span>'
        )
    parts.append(str(_format_context_text(session)))
    return HTML(f'{"  ".join(parts)}')


def build_statusline_data(session: MorgenSession) -> VSplit:
    """Construye la statusline inferior con badges agrupados."""
    return VSplit(
        [
            Window(
                FormattedTextControl(lambda: _left_section(session)),
                style="class:statusline",
            ),
            Window(
                FormattedTextControl(lambda: _center_section(session)),
                align=WindowAlign.CENTER,
                style="class:statusline",
            ),
            Window(
                FormattedTextControl(lambda: _right_section(session)),
                align=WindowAlign.RIGHT,
                style="class:statusline",
            ),
        ],
        height=1,
        style="class:statusline",
    )


build_statusline = build_statusline_data
