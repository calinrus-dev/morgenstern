"""Tests para GeminiClient usando el SDK google-genai."""

from typing import Any

import pytest

from herramientas.providers import GeminiClient, RespuestaLLM


@pytest.mark.asyncio
async def test_gemini_client_generate_devuelve_respuesta(fake_gemini: Any) -> None:
    client = GeminiClient(api_key="fake-key", model="gemini-test")
    client._client = fake_gemini.Client(api_key="fake-key")
    resp = await client.generate("Eres un asistente.", "Hola")

    assert isinstance(resp, RespuestaLLM)
    assert resp.texto == "Respuesta Gemini"
    assert resp.proveedor == "gemini"
    assert resp.modelo == "gemini-test"
    assert resp.tokens_entrada == 7
    assert resp.tokens_salida == 3

    last = client._client.aio.models.last_kwargs
    assert last["model"] == "gemini-test"
    assert last["contents"] == "Hola"
    config = last["config"]
    assert config.kwargs["system_instruction"] == "Eres un asistente."
    assert config.kwargs["temperature"] == client.temperature
    assert config.kwargs["max_output_tokens"] == client.max_tokens


@pytest.mark.asyncio
async def test_gemini_client_llamar_llm_nativo_traduce_mensajes_y_tools(
    fake_gemini: Any,
) -> None:
    client = GeminiClient(api_key="fake-key", model="gemini-test")
    mensajes = [
        {"role": "system", "content": "Eres un asistente."},
        {"role": "user", "content": "Hola"},
        {"role": "assistant", "content": "¿Qué necesitas?"},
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

    client._client = fake_gemini.Client(api_key="fake-key")
    resp = await client.llamar_llm_nativo(mensajes, esquema_tools)

    assert isinstance(resp, RespuestaLLM)
    assert resp.texto == "Respuesta Gemini"
    assert resp.proveedor == "gemini"
    assert resp.modelo == "gemini-test"
    assert resp.tokens_entrada == 7
    assert resp.tokens_salida == 3

    last = client._client.aio.models.last_kwargs
    assert last["model"] == "gemini-test"
    contents = last["contents"]
    assert len(contents) == 3
    assert contents[0].kwargs["role"] == "user"
    assert contents[1].kwargs["role"] == "model"
    assert contents[2].kwargs["role"] == "user"

    config = last["config"]
    assert config.kwargs["system_instruction"] == "Eres un asistente."
    tools = config.kwargs["tools"]
    assert len(tools) == 1
    declarations = tools[0].kwargs["function_declarations"]
    assert len(declarations) == 1
    assert declarations[0].kwargs["name"] == "buscar"
    assert declarations[0].kwargs["description"] == "Busca información."
    assert declarations[0].kwargs["parameters"]["type"] == "object"


@pytest.mark.asyncio
async def test_gemini_client_traduce_function_call_de_respuesta(fake_gemini: Any) -> None:
    class FakeFunctionCall:
        def __init__(self):
            self.name = "buscar"
            self.args = {"query": "test"}

    class FakePart:
        def __init__(self):
            self.text = ""
            self.function_call = FakeFunctionCall()

    class FakeContent:
        def __init__(self):
            self.parts = [FakePart()]

    class FakeCandidate:
        def __init__(self):
            self.content = FakeContent()

    class FakeResponse:
        def __init__(self):
            self.candidates = [FakeCandidate()]
            self.usage_metadata = None

    class FakeModels:
        async def generate_content(self, **_kwargs):
            return FakeResponse()

    class FakeClient:
        def __init__(self, **_kwargs):
            self.aio = type("FakeAio", (), {"models": FakeModels()})()

    client = GeminiClient(api_key="fake-key")
    client._client = FakeClient(api_key="fake-key")

    resp = await client.llamar_llm_nativo([{"role": "user", "content": "busca"}])

    assert resp.texto == ""
    assert resp.tool_calls == [
        {
            "id": "",
            "function": {"name": "buscar", "arguments": '{"query": "test"}'},
        }
    ]
