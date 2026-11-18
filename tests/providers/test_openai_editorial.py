"""Contrato HTTP del asistente editorial con el SDK real y transporte offline."""

import json
from typing import Any
from unittest.mock import patch

import httpx
import openai
import pytest

from herramientas.config import EDITORIAL_MODEL
from herramientas.desktop import bridge
from herramientas.providers import OpenAIClient


@pytest.fixture
def openai_transport(monkeypatch: pytest.MonkeyPatch) -> list[httpx.Request]:
    requests: list[httpx.Request] = []

    def respond(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.path == "/v1/responses":
            return httpx.Response(
                200,
                json={
                    "id": "resp_demo",
                    "object": "response",
                    "status": "completed",
                    "model": EDITORIAL_MODEL,
                    "output": [
                        {
                            "type": "message",
                            "id": "msg_demo",
                            "role": "assistant",
                            "status": "completed",
                            "content": [
                                {
                                    "type": "output_text",
                                    "text": "Versión revisada",
                                    "annotations": [],
                                }
                            ],
                        }
                    ],
                    "usage": {
                        "input_tokens": 30,
                        "output_tokens": 20,
                        "total_tokens": 50,
                        "output_tokens_details": {"reasoning_tokens": 12},
                    },
                },
            )
        return httpx.Response(
            200,
            json={
                "id": "chat_demo",
                "object": "chat.completion",
                "model": "gpt-5.4-mini",
                "choices": [{"index": 0, "message": {"role": "assistant", "content": "Texto"}}],
                "usage": {
                    "prompt_tokens": 30,
                    "completion_tokens": 20,
                    "total_tokens": 50,
                    "completion_tokens_details": {"reasoning_tokens": 12},
                },
            },
        )

    real_client = openai.AsyncOpenAI

    def offline_client(**kwargs: Any) -> openai.AsyncOpenAI:
        return real_client(
            **kwargs,
            http_client=httpx.AsyncClient(
                transport=httpx.MockTransport(respond),
            ),
        )

    monkeypatch.setattr(openai, "AsyncOpenAI", offline_client)
    monkeypatch.setenv("OPENAI_API_KEY", "test-only-placeholder")
    return requests


async def test_web_chat_usa_una_peticion_limitada(openai_transport, monkeypatch):
    monkeypatch.setenv("MORGENSTERN_WEB_CHAT", "1")
    monkeypatch.setenv("OPENAI_BASE_URL", "http://example.invalid/v1")
    monkeypatch.setenv("LLM_MAX_TOKENS", "65000")
    book = await bridge.dispatch(
        {"action": "create_project", "title": "Prueba", "schema": "novela"}
    )
    await bridge.dispatch({"action": "settings", "provider": "mock", "model": "otro"})
    with patch("herramientas.services.context_shield.ContextShield.proteger_mensajes") as shield:
        result = await bridge.dispatch(
            {
                "action": "chat",
                "project": book["slug"],
                "context": "文" * 9000,
                "message": "Edita",
            }
        )
    shield.assert_not_called()
    assert result["messages"][-1]["content"] == "Versión revisada"
    assert result["tokens"] == 50
    assert len(openai_transport) == 1
    request = openai_transport[0]
    assert str(request.url) == "https://api.openai.com/v1/responses"
    body = json.loads(request.content)
    assert body["model"] == EDITORIAL_MODEL
    assert body["max_output_tokens"] == 1024
    assert body["store"] is False
    assert "temperature" not in body
    assert len((body["instructions"] + body["input"]).encode()) <= 12_288
    assert body["input"].endswith("Edita")

    with pytest.raises(ValueError, match="Acorta"):
        await bridge.dispatch({"action": "chat", "project": book["slug"], "message": "文" * 2000})
    assert len(openai_transport) == 1


async def test_openai_chat_completions_tokens_visibles(openai_transport):
    async with OpenAIClient(model="gpt-5.4-mini") as client:
        result = await client.generate("Estilo", "Texto")
    body = json.loads(openai_transport[0].content)
    assert "max_completion_tokens" in body
    assert "temperature" not in body and "max_tokens" not in body
    assert (result.tokens_salida, result.tokens_razonamiento, result.tokens_salida_efectivos) == (
        8,
        12,
        20,
    )


async def test_openai_tools_responses_historial(openai_transport):
    async with OpenAIClient(model=EDITORIAL_MODEL) as client:
        await client.llamar_llm_nativo(
            [
                {"role": "user", "content": "Lee"},
                {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [
                        {"id": "llamada1", "function": {"name": "leer", "arguments": "{}"}},
                    ],
                },
                {"role": "tool", "tool_call_id": "llamada1", "content": "Una escena"},
            ],
            [
                {
                    "type": "function",
                    "function": {
                        "name": "leer",
                        "parameters": {"type": "object", "properties": {}},
                    },
                }
            ],
        )
    body = json.loads(openai_transport[0].content)
    assert body["tools"][0]["name"] == "leer"
    assert body["input"][1]["type"] == "function_call"
    assert body["input"][2] == {
        "type": "function_call_output",
        "call_id": "llamada1",
        "output": "Una escena",
    }


async def test_workspace_estado_openai_sin_credenciales(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "placeholder-privado")
    workspace = await bridge.dispatch({"action": "workspace"})
    assert workspace["openai"]["configured"] is True
    assert workspace["openai"]["officialEndpoint"] is True
    assert workspace["openai"]["defaultModel"] == EDITORIAL_MODEL
    assert "placeholder-privado" not in json.dumps(workspace)
    monkeypatch.delenv("OPENAI_API_KEY")
    workspace = await bridge.dispatch({"action": "workspace"})
    assert workspace["openai"]["configured"] is False


async def test_web_no_reintenta_si_el_proveedor_falla(monkeypatch):
    attempts = 0

    def unavailable(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(503, json={"error": {"message": "Servicio no disponible"}})

    native = openai.AsyncOpenAI
    monkeypatch.setattr(
        openai,
        "AsyncOpenAI",
        lambda **kwargs: native(
            **kwargs, http_client=httpx.AsyncClient(transport=httpx.MockTransport(unavailable))
        ),
    )
    async with OpenAIClient(api_key="test-offline", web_editorial=True) as client:
        with pytest.raises(openai.InternalServerError):
            await client.generate("Edita", "Una frase")
    assert attempts == 1
