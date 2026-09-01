"""Almacén de mensajes para el CLI conversacional de MORGENSTERN."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any, Literal


@dataclass
class Message:
    """Mensaje genérico del chat."""

    role: Literal["user", "assistant", "system", "tool"]
    content: str
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class ToolCallMessage:
    """Representación de una llamada a herramienta y su resultado."""

    tool_name: str
    args: dict[str, Any]
    result: str = ""
    status: Literal["calling", "done", "error"] = "calling"


@dataclass
class Confirmation:
    """Confirmación humana pendiente generada por una herramienta."""

    tool_name: str
    task_id: str
    preview: str
    arguments: dict[str, Any]


class MessageStore:
    """Almacena el historial visible del CLI conversacional."""

    def __init__(self) -> None:
        self._messages: list[Message | ToolCallMessage] = []
        self._pending_confirmations: list[Confirmation] = []

    def add_user(self, text: str) -> None:
        """Añade un mensaje del usuario."""
        self._messages.append(Message(role="user", content=text))

    def add_assistant(self, text: str) -> None:
        """Añade un mensaje del asistente."""
        self._messages.append(Message(role="assistant", content=text))

    def add_system(self, text: str) -> None:
        """Añade un mensaje de sistema/estado."""
        self._messages.append(Message(role="system", content=text))

    def add_tool_call(self, name: str, args: dict[str, Any]) -> int:
        """Añade una llamada a herramienta pendiente de resultado.

        Devuelve el índice interno para poder actualizar el resultado después.
        """
        self._messages.append(ToolCallMessage(tool_name=name, args=args))
        return len(self._messages) - 1

    def update_tool_result(
        self, idx: int, result: str, error: bool = False
    ) -> None:
        """Actualiza el resultado de una llamada a herramienta."""
        if idx < 0 or idx >= len(self._messages):
            return
        item = self._messages[idx]
        if isinstance(item, ToolCallMessage):
            item.result = result
            item.status = "error" if error else "done"

    def add_confirmation(self, confirmation: Confirmation) -> None:
        """Registra una confirmación humana pendiente."""
        self._pending_confirmations.append(confirmation)

    def resolve_confirmation(self, accepted: bool) -> Confirmation | None:
        """Resuelve la confirmación más antigua y la devuelve."""
        if not self._pending_confirmations:
            return None
        confirmation = self._pending_confirmations.pop(0)
        status = "aceptada" if accepted else "rechazada"
        self.add_system(f"Confirmación {status}: {confirmation.tool_name} ({confirmation.task_id})")
        return confirmation

    @property
    def pending_confirmations(self) -> list[Confirmation]:
        """Cola de confirmaciones pendientes."""
        return list(self._pending_confirmations)

    def to_chat_history(self) -> list[dict[str, Any]]:
        """Devuelve el historial en formato de lista de dicts.

        Compatible con la persistencia heredada de ``MorgenSession``.
        """
        history: list[dict[str, Any]] = []
        for item in self._messages:
            if isinstance(item, Message):
                history.append({"role": item.role, "content": item.content})
            elif isinstance(item, ToolCallMessage):
                history.append({
                    "role": "tool",
                    "name": item.tool_name,
                    "content": f"[{item.status}] {item.result}",
                })
        return history

    def clear(self) -> None:
        """Vacía el historial visible."""
        self._messages.clear()

    def last_assistant_message(self) -> str | None:
        """Devuelve el contenido del último mensaje del asistente, si existe."""
        for item in reversed(self._messages):
            if isinstance(item, Message) and item.role == "assistant":
                return item.content
        return None

    def __iter__(self) -> Iterator[Message | ToolCallMessage]:
        """Itera sobre todos los mensajes almacenados."""
        yield from self._messages

    def __len__(self) -> int:
        """Número de mensajes almacenados."""
        return len(self._messages)
