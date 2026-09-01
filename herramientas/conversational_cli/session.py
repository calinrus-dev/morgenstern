"""Sesión conversacional que envuelve ``MorgenSession``."""

from __future__ import annotations

from datetime import datetime
from types import SimpleNamespace
from typing import Any, Literal, cast

from herramientas.conversational_cli.message_store import Confirmation, Message, MessageStore
from herramientas.conversational_cli.models import TodoItem
from herramientas.paths import ROOT_DIR
from herramientas.services import WorkSchema, cargar_esquema_proyecto
from herramientas.services.session_state import MorgenSession

# Alias de roles legacy (TUI antigua) → formato canónico.
_ROLE_ALIASES = {"agente": "assistant"}


class ConversationalSession:
    """Envoltorio conversacional sobre el estado puro de ``MorgenSession``."""

    def __init__(self, *, llm_provider: str | None = None, llm_model: str | None = None) -> None:
        self._morgen = MorgenSession(llm_provider=llm_provider, llm_model=llm_model)
        self._store = MessageStore()
        self.pending_autopilot_plan: list[dict[str, Any]] | None = None
        self.pending_autopilot_objective: str | None = None
        self.goal: str | None = None
        self.auto_mode: bool = False
        self.todo_items: list[TodoItem] = []
        self._import_chat_history()

    def _import_chat_history(self) -> None:
        """Carga el chat persistente en el almacén conversacional.

        Acepta tanto el formato canónico (``role``/``content``) como el
        legacy de la TUI antigua (``rol``/``mensaje``), normalizando en
        memoria al formato canónico. Al guardar, el fichero queda migrado
        silenciosamente a ``role``/``content``.
        """
        for msg in self._morgen.chat_history:
            role = str(msg.get("role") or msg.get("rol") or "")
            role = _ROLE_ALIASES.get(role, role)
            content = msg.get("content", msg.get("mensaje", ""))
            if role in ("user", "assistant", "system", "tool"):
                rol_valido = cast("Literal['user', 'assistant', 'system', 'tool']", role)
                self._store._messages.append(
                    Message(role=rol_valido, content=str(content))
                )

    @property
    def morgen_session(self) -> MorgenSession:
        """Acceso al estado puro subyacente."""
        return self._morgen

    @property
    def store(self) -> MessageStore:
        """Almacén de mensajes visible."""
        return self._store

    @property
    def project(self) -> str | None:
        """Proyecto activo."""
        return self._morgen.active_project

    @property
    def slugs(self) -> tuple[str, ...]:
        """Slugs del nodo activo."""
        nodo = self._morgen.active_node
        if nodo is None:
            return ()
        slugs = getattr(nodo, "slugs", None)
        if slugs:
            return tuple(slugs)
        arco = getattr(nodo, "arco", None)
        capitulo = getattr(nodo, "capitulo", None)
        if arco and capitulo:
            return (arco, capitulo)
        return ()

    @property
    def is_leaf(self) -> bool:
        """Indica si el nodo activo es un nivel hoja según el esquema."""
        nodo = self._morgen.active_node
        if nodo is None:
            return False
        proyecto = getattr(nodo, "proyecto", None)
        slugs = getattr(nodo, "slugs", None)
        if not proyecto or slugs is None:
            return False
        try:
            schema: WorkSchema = cargar_esquema_proyecto(proyecto, root_dir=ROOT_DIR)
        except Exception:
            return False
        return len(slugs) == len(schema.niveles)

    @property
    def llm_client(self) -> Any:
        """Cliente LLM activo."""
        return self._morgen.llm_client

    @property
    def active_node(self) -> SimpleNamespace | None:
        """Nodo activo envuelto en ``SimpleNamespace``."""
        return self._morgen.active_node

    def _auto_save_chat(self) -> None:
        """Guarda el chat visible en la sesión persistente actual."""
        self._morgen.chat_history = self._store.to_chat_history()
        self._morgen.save_chat()

    def set_active_project(self, proyecto: str | None) -> None:
        """Cambia el proyecto activo y carga su chat por defecto."""
        self._auto_save_chat()
        self._morgen.set_active_project(proyecto)
        self._morgen.active_node = None
        self._morgen.set_chat_session("default")
        self._store.clear()
        self._import_chat_history()

    def clear_project(self) -> None:
        """Vuelve al modo global sin proyecto ni nodo activo."""
        self._auto_save_chat()
        self._morgen.set_active_project(None)
        self._morgen.active_node = None
        self._morgen.set_chat_session("default")
        self._store.clear()

    def set_active_node(self, slugs: tuple[str, ...]) -> None:
        """Cambia el nodo activo dentro del proyecto actual.

        Si ``slugs`` está vacío, se sitúa en la raíz del proyecto (obra).
        """
        proyecto = self.project
        if not proyecto:
            raise ValueError("No hay proyecto activo.")

        schema = cargar_esquema_proyecto(proyecto, root_dir=ROOT_DIR)
        niveles = schema.niveles
        if len(slugs) > len(niveles):
            raise ValueError(
                f"El esquema '{schema.slug}' solo tiene {len(niveles)} niveles."
            )

        nodo_kwargs: dict[str, Any] = {
            "tipo": "obra",
            "proyecto": proyecto,
            "arco": None,
            "capitulo": None,
            "slugs": list(slugs),
            "schema": schema.slug,
            "ruta": ROOT_DIR / "proyectos" / proyecto,
        }
        if slugs:
            ultimo_idx = len(slugs) - 1
            nodo_kwargs["tipo"] = niveles[ultimo_idx].slug
            nodo_kwargs["arco"] = slugs[0] if len(slugs) >= 1 else None
            nodo_kwargs["capitulo"] = slugs[1] if len(slugs) >= 2 else None
            nodo_kwargs["ruta"] = schema.ruta_nivel(
                proyecto, *slugs, root_dir=ROOT_DIR
            )

        nodo = SimpleNamespace(**nodo_kwargs)
        self._auto_save_chat()
        self._morgen.set_active_node(nodo)
        self._morgen.set_chat_session("default")
        self._store.clear()
        if len(slugs) == len(niveles):
            self._morgen.chat_history = self._morgen.load_chat()
            self._import_chat_history()

    def change_llm(self, proveedor: str | None, modelo: str | None) -> None:
        """Cambia el proveedor/modelo LLM en caliente."""
        self._morgen.change_llm(proveedor, modelo)

    def save_chat(self) -> None:
        """Persiste el historial actual."""
        self._morgen.chat_history = self._store.to_chat_history()
        self._morgen.save_chat()

    def list_chat_sessions(self) -> list[str]:
        """Lista las sesiones de chat disponibles para el nodo hoja activo."""
        return self._morgen.list_chat_sessions()

    def switch_chat_session(self, sesion: str) -> None:
        """Cambia a otra sesión de chat, guardando la actual primero."""
        self._auto_save_chat()
        self._morgen.set_chat_session(sesion)
        self._store.clear()
        self._morgen.chat_history = self._morgen.load_chat()
        self._import_chat_history()

    def new_chat_session(self, nombre: str | None = None) -> str:
        """Crea una nueva sesión de chat vacía y la activa."""
        self._auto_save_chat()
        base = nombre or f"chat_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        sesiones = set(self._morgen.list_chat_sessions())
        if base not in sesiones:
            nombre_final = base
        else:
            i = 1
            while f"{base}_{i}" in sesiones:
                i += 1
            nombre_final = f"{base}_{i}"
        self._morgen.set_chat_session(nombre_final)
        self._morgen.chat_history = []
        self._store.clear()
        self._morgen.save_chat()
        return nombre_final

    def rename_chat_session(self, viejo: str, nuevo: str) -> str:
        """Renombra una sesión de chat persistente."""
        self._auto_save_chat()
        ruta_vieja = self._morgen._ruta_chat_persistente(viejo)
        ruta_nueva = self._morgen._ruta_chat_persistente(nuevo)
        if ruta_vieja is None or not ruta_vieja.exists():
            raise ValueError(f"Chat '{viejo}' no encontrado.")
        if ruta_nueva is None:
            raise ValueError("No se puede determinar la ruta del chat.")
        if ruta_nueva.exists():
            raise ValueError(f"Ya existe un chat llamado '{nuevo}'.")
        ruta_nueva.parent.mkdir(parents=True, exist_ok=True)
        ruta_vieja.replace(ruta_nueva)
        if self._morgen.chat_session == viejo:
            self._morgen.set_chat_session(nuevo)
        return nuevo

    def delete_chat_session(self, sesion: str) -> None:
        """Elimina una sesión de chat persistente. Si es la activa, vuelve a default."""
        self._auto_save_chat()
        ruta = self._morgen._ruta_chat_persistente(sesion)
        if ruta is None or not ruta.exists():
            raise ValueError(f"Chat '{sesion}' no encontrado.")
        era_activa = self._morgen.chat_session == sesion
        ruta.unlink()
        if era_activa:
            self._morgen.set_chat_session("default")
            self._morgen.chat_history = self._morgen.load_chat()
            self._store.clear()
            self._import_chat_history()

    def add_pending_confirmation(self, confirmation: Confirmation) -> None:
        """Añade una confirmación pendiente."""
        self._store.add_confirmation(confirmation)

    def resolve_pending_confirmation(self, accepted: bool) -> Confirmation | None:
        """Resuelve la confirmación más antigua."""
        return self._store.resolve_confirmation(accepted)

    def set_pending_autopilot(self, plan: list[dict[str, Any]], objective: str) -> None:
        """Almacena un plan de autopilot pendiente de confirmación."""
        self.pending_autopilot_plan = plan
        self.pending_autopilot_objective = objective

    def clear_pending_autopilot(self) -> None:
        """Limpia el plan de autopilot pendiente."""
        self.pending_autopilot_plan = None
        self.pending_autopilot_objective = None

    def set_goal(self, goal: str | None) -> None:
        """Establece o borra el objetivo de sesión."""
        self.goal = goal

    def set_auto_mode(self, enabled: bool) -> None:
        """Activa/desactiva el modo AUTO."""
        self.auto_mode = enabled

    def add_todo(self, item: TodoItem) -> None:
        """Añade una tarea al TODO list."""
        self.todo_items.append(item)

    def clear_todos(self) -> None:
        """Limpia el TODO list."""
        self.todo_items.clear()

    def find_todo(self, item_id: str) -> TodoItem | None:
        """Busca una tarea por id."""
        for item in self.todo_items:
            if item.id == item_id:
                return item
        return None
