"""Tests del almacén de mensajes conversacional."""

from __future__ import annotations

from herramientas.conversational_cli.message_store import (
    Confirmation,
    Message,
    MessageStore,
    ToolCallMessage,
)


def test_add_messages() -> None:
    store = MessageStore()
    store.add_user("hola")
    store.add_assistant("adiós")
    store.add_system("listo")
    assert len(store) == 3
    messages = list(store)
    assert messages[0] == Message(role="user", content="hola")
    assert messages[1] == Message(role="assistant", content="adiós")
    assert messages[2] == Message(role="system", content="listo")


def test_tool_call_lifecycle() -> None:
    store = MessageStore()
    idx = store.add_tool_call("read", {"ruta": "x.md"})
    assert isinstance(list(store)[idx], ToolCallMessage)
    store.update_tool_result(idx, "contenido", error=False)
    tool = list(store)[idx]
    assert isinstance(tool, ToolCallMessage)
    assert tool.status == "done"
    assert tool.result == "contenido"


def test_update_tool_result_out_of_bounds() -> None:
    store = MessageStore()
    store.update_tool_result(5, "nada")  # no debe lanzar
    assert len(store) == 0


def test_confirmation_queue() -> None:
    store = MessageStore()
    c = Confirmation(tool_name="create_artifact", task_id="t1", preview="p", arguments={})
    store.add_confirmation(c)
    assert len(store.pending_confirmations) == 1
    resolved = store.resolve_confirmation(accepted=True)
    assert resolved == c
    assert not store.pending_confirmations
    last = list(store)[-1]
    assert isinstance(last, Message) and last.role == "system"


def test_to_chat_history() -> None:
    store = MessageStore()
    store.add_user("hola")
    idx = store.add_tool_call("read", {})
    store.update_tool_result(idx, "ok")
    history = store.to_chat_history()
    assert history[0] == {"role": "user", "content": "hola"}
    assert history[1]["role"] == "tool"
    assert "ok" in history[1]["content"]


def test_clear() -> None:
    store = MessageStore()
    store.add_user("x")
    store.clear()
    assert len(store) == 0


def test_last_assistant_message() -> None:
    store = MessageStore()
    assert store.last_assistant_message() is None
    store.add_user("hola")
    store.add_assistant("respuesta")
    store.add_system("ok")
    assert store.last_assistant_message() == "respuesta"
