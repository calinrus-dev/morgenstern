"""Estado de sesión del CLI de MORGENSTERN.

MorgenSession centraliza todo el estado mutable de una sesión interactiva:
proyecto/nodo activo, historial de chat, máquina de estados, registro de tareas,
cliente LLM y context shield. No realiza renderizado ni I/O de terminal.

Ubicación neutra compartida por las distintas interfaces de usuario
(``conversational_cli`` y la legacy ``cli_app``), que lo importan desde aquí.
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from herramientas import paths as paths_mod
from herramientas.providers import LLMClient, crear_cliente_llm
from herramientas.services.context_shield import ContextShield
from herramientas.services.git_checkpoint import GitCheckpointError, GitCheckpointService
from herramientas.services.state_machine import FlightMode, StateMachine
from herramientas.services.task_registry import TaskRegistry
from herramientas.services.work_schema import cargar_esquema_proyecto

logger = logging.getLogger("morgenstern.services.session_state")

Message = dict[str, Any]


class MorgenSession:
    """Estado puro de la sesión CLI."""

    def __init__(
        self,
        *,
        llm_provider: str | None = None,
        llm_model: str | None = None,
    ) -> None:
        self.active_project: str | None = None
        self.active_node: SimpleNamespace | None = None
        self.chat_session = "default"
        self.chat_history: list[Message] = []
        self.archivo_adjunto: tuple[str, str] | None = None
        self._llm_provider = llm_provider
        self._llm_model = llm_model
        self._proyectos_checkpoint_inicial: set[str] = set()
        self._running = False

        self.state_machine = StateMachine(FlightMode.MANUAL)
        self.task_registry = TaskRegistry()
        self.llm_client: LLMClient | None = None
        self.context_shield: ContextShield | None = None
        self.pending_confirmation: dict[str, Any] | None = None

        self._inicializar_llm()
        self.detect_project_from_cwd()

    # ── Proyecto / nodo activo ─────────────────────────────────────────────

    def detect_project_from_cwd(self) -> None:
        """Activa proyecto/nodo si cwd está dentro de /proyectos/.

        Utiliza el ``WorkSchema`` activo para interpretar la jerarquía real de
        carpetas y, si el cwd apunta a un nivel hoja, carga automáticamente el
        chat persistente.
        """
        try:
            rel = Path.cwd().relative_to(paths_mod.PROYECTOS_DIR)
        except ValueError:
            return
        partes = rel.parts
        if not partes:
            return
        proyecto = partes[0]
        schema = cargar_esquema_proyecto(proyecto, root_dir=paths_mod.ROOT_DIR)
        niveles = schema.niveles
        slugs: list[str] = []
        idx = 1
        for nivel in niveles:
            if idx + 1 >= len(partes) or partes[idx] != nivel.plural:
                break
            slugs.append(partes[idx + 1])
            idx += 2

        nodo_kwargs: dict[str, Any] = {
            "tipo": "obra",
            "proyecto": proyecto,
            "arco": None,
            "capitulo": None,
            "slugs": slugs,
            "schema": schema.slug,
            "ruta": paths_mod.ruta_proyecto(proyecto),
        }
        if slugs:
            ultimo_idx = len(slugs) - 1
            nodo_kwargs["tipo"] = niveles[ultimo_idx].slug
            nodo_kwargs["arco"] = slugs[0] if len(slugs) >= 1 else None
            nodo_kwargs["capitulo"] = slugs[1] if len(slugs) >= 2 else None
            nodo_kwargs["ruta"] = schema.ruta_nivel(
                proyecto, *slugs, root_dir=paths_mod.ROOT_DIR
            )

        nodo = SimpleNamespace(**nodo_kwargs)
        self.set_active_node(nodo)
        if len(slugs) == len(niveles):
            self.chat_history = self.load_chat()

    def set_active_project(self, proyecto: str | None) -> None:
        """Cambia el proyecto activo y recrea state_machine/task_registry."""
        self.active_project = proyecto
        self._sync_project_state()

    def set_active_node(self, nodo: SimpleNamespace | None) -> None:
        """Cambia el nodo activo y propaga el proyecto."""
        if nodo is not None and getattr(nodo, "proyecto", None):
            self.active_project = nodo.proyecto
        self.active_node = nodo
        self._sync_project_state()

    def _sync_project_state(self) -> None:
        """Sincroniza state_machine y task_registry con el proyecto activo."""
        proyecto = self.active_project
        if self.state_machine._proyecto == proyecto:
            return
        if proyecto:
            self.state_machine = StateMachine(FlightMode.MANUAL, proyecto=proyecto)
            self.task_registry = TaskRegistry(proyecto=proyecto)
            self.task_registry.cargar()
            self.ensure_git_checkpoint(proyecto)
        else:
            self.state_machine = StateMachine(FlightMode.MANUAL)
            self.task_registry = TaskRegistry()

    # ── LLM ────────────────────────────────────────────────────────────────

    def _inicializar_llm(self) -> None:
        try:
            self.llm_client = crear_cliente_llm(
                self._llm_provider or os.getenv("LLM_PROVIDER"),
                self._llm_model,
            )
            self.context_shield = ContextShield(
                modelo=getattr(self.llm_client, "model", None),
                llm_client=self.llm_client,
            )
        except Exception as exc:
            logger.warning("No se pudo inicializar el cliente LLM: %s", exc)
            self.llm_client = None
            self.context_shield = ContextShield()

    def change_llm(self, proveedor: str | None, modelo: str | None) -> None:
        """Cambia proveedor y/o modelo del cliente LLM en caliente."""
        self._llm_provider = proveedor
        self._llm_model = modelo
        try:
            self.llm_client = crear_cliente_llm(
                self._llm_provider or os.getenv("LLM_PROVIDER"),
                self._llm_model,
            )
            self.context_shield = ContextShield(
                modelo=getattr(self.llm_client, "model", None),
                llm_client=self.llm_client,
            )
        except Exception as exc:
            logger.warning("No se pudo cambiar el modelo: %s", exc)
            self.llm_client = None
            self.context_shield = ContextShield()

    # ── Chat ─────────────────────────────────────────────────────────────────

    def _ruta_base_chats(self) -> Path | None:
        """Devuelve la carpeta base donde se almacenan los chats del nodo activo."""
        nodo = self.active_node
        if not nodo:
            return None
        ruta_nodo = getattr(nodo, "ruta", None)
        if ruta_nodo:
            return Path(ruta_nodo) / ".agentes"
        proyecto = getattr(nodo, "proyecto", None)
        slugs = getattr(nodo, "slugs", None)
        if proyecto and slugs:
            return (
                paths_mod.ruta_nivel_hoja(proyecto, *slugs, root_dir=paths_mod.ROOT_DIR)
                / ".agentes"
            )
        return None

    def _ruta_chat_persistente(self, sesion: str | None = None) -> Path | None:
        """Devuelve la ruta de persistencia del chat activo o None."""
        nodo = self.active_node
        if not nodo:
            return None
        base = self._ruta_base_chats()
        if base is not None:
            sesion = sesion or self.chat_session
            if sesion == "default":
                return base / "sesion_chat.json"
            return base / "chats" / f"{sesion}.json"
        proyecto = getattr(nodo, "proyecto", None)
        arco = getattr(nodo, "arco", None)
        capitulo = getattr(nodo, "capitulo", None)
        if proyecto and arco and capitulo:
            return paths_mod.ruta_chat(proyecto, arco, capitulo, sesion or self.chat_session)
        return None

    def list_chat_sessions(self) -> list[str]:
        """Lista los nombres de sesiones de chat disponibles para el nodo activo."""
        base = self._ruta_base_chats()
        if base is None:
            return []
        sesiones: list[str] = []
        default = base / "sesion_chat.json"
        if default.exists():
            sesiones.append("default")
        chats_dir = base / "chats"
        if chats_dir.is_dir():
            for path in sorted(chats_dir.glob("*.json")):
                sesiones.append(path.stem)
        return sesiones

    def set_chat_session(self, sesion: str) -> None:
        """Cambia el nombre de la sesión de chat activa."""
        if not sesion:
            raise ValueError("El nombre de sesión no puede estar vacío.")
        if "/" in sesion or "\\" in sesion:
            raise ValueError("El nombre de sesión no puede contener separadores de ruta.")
        self.chat_session = sesion

    def load_chat(self, sesion: str | None = None) -> list[Message]:
        """Carga el historial de chat persistente si existe."""
        ruta = self._ruta_chat_persistente(sesion)
        if ruta is None or not ruta.exists():
            return []
        try:
            data = json.loads(ruta.read_text(encoding="utf-8"))
            if isinstance(data, list):
                return data
        except (json.JSONDecodeError, OSError) as exc:
            logger.warning("No se pudo cargar chat: %s", exc)
        return []

    def save_chat(self, sesion: str | None = None) -> None:
        """Persiste el historial de chat actual."""
        ruta = self._ruta_chat_persistente(sesion)
        if ruta is None:
            return
        ruta.parent.mkdir(parents=True, exist_ok=True)
        tmp = ruta.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.chat_history, ensure_ascii=False), encoding="utf-8")
        tmp.replace(ruta)

    # ── Git checkpoints ──────────────────────────────────────────────────────

    def ensure_git_checkpoint(self, proyecto: str) -> None:
        """Crea un checkpoint inicial por proyecto una sola vez por sesión."""
        if proyecto in self._proyectos_checkpoint_inicial:
            return
        self._proyectos_checkpoint_inicial.add(proyecto)
        try:
            servicio = GitCheckpointService(proyecto)
            servicio.asegurar_repo()
            servicio.checkpoint("checkpoint inicial de la sesión CLI")
        except GitCheckpointError as exc:
            logger.warning("No se pudo crear checkpoint inicial: %s", exc)
