"""Tests para AnthropicClient."""

from typing import Any
from unittest.mock import MagicMock

import pytest

from herramientas.providers import AnthropicClient, RespuestaLLM


@pytest.mark.asyncio
async def test_anthropic_client_llamar_llm_nativo_traduce_mensajes_y_tools(
    fake_anthropic: Any,
) -> None:
    client = AnthropicClient(api_key="fake-key", model="claude-test")

    async def create_with_text(**kwargs):
        client._client.messages.last_kwargs = kwargs
        text_block = MagicMock()
        text_block.type = "text"
        text_block.text = "Respuesta Anthropic"
        return fake_anthropic.FakeMessage(
            content=[text_block],
            usage=fake_anthropic.FakeUsage(10, 5),
        )

    client._client.messages.create = create_with_text

    mensajes = [
        {"role": "system", "content": "Eres un asistente."},
        {"role": "user", "content": "Hola"},
        {"role": "tool", "content": "resultado", "tool_call_id": "tc-1"},
    ]
    esquema_tools = [
        {
            "type": "function",
            "function": {
                "name": "buscar",
                "description": "Busca información.",
                "parameters": {
                    "type": "object",
                    "properties": {"query": {"type": "string"}},
                    "required": ["query"],
                },
            },
        }
    ]

    resp = await client.llamar_llm_nativo(mensajes, esquema_tools)

    assert isinstance(resp, RespuestaLLM)
    assert resp.texto == "Respuesta Anthropic"
    assert resp.proveedor == "anthropic"
    assert resp.modelo == "claude-test"

    create_kwargs = client._client.messages.last_kwargs
    assert create_kwargs is not None
    assert create_kwargs["system"] == "Eres un asistente."
    assert create_kwargs["messages"] == [
        {"role": "user", "content": "Hola"},
        {
            "role": "user",
            "content": [{"type": "tool_result", "tool_use_id": "tc-1", "content": "resultado"}],
        },
    ]
    assert create_kwargs["tools"] == [
        {
            "name": "buscar",
            "description": "Busca información.",
            "input_schema": {
                "type": "object",
                "properties": {"query": {"type": "string"}},
                "required": ["query"],
            },
        }
    ]
    assert create_kwargs["tool_choice"] == {"type": "auto"}


@pytest.mark.asyncio
async def test_anthropic_client_traduce_tool_calls_de_respuesta(fake_anthropic: Any) -> None:
    client = AnthropicClient(api_key="fake-key")

    class FakeToolUseBlock:
        def __init__(self):
            self.type = "tool_use"
            self.id = "tu-1"
            self.name = "buscar"
            self.input = {"query": "test"}

    class FakeTextBlock:
        def __init__(self):
            self.type = "text"
            self.text = "Usaré la herramienta."

    async def create_with_tool(**kwargs):
        client._client.messages.last_kwargs = kwargs
        return fake_anthropic.FakeMessage(
            content=[FakeTextBlock(), FakeToolUseBlock()],
            usage=fake_anthropic.FakeUsage(4, 2),
        )

    client._client.messages.create = create_with_tool

    resp = await client.llamar_llm_nativo([{"role": "user", "content": "busca"}])

    assert resp.texto == "Usaré la herramienta."
    assert resp.tool_calls == [
        {
            "id": "tu-1",
            "function": {"name": "buscar", "arguments": '{"query": "test"}'},
        }
    ]
