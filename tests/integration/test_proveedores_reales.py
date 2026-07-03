"""Tests de integración opt-in contra APIs reales.

Ejecutar con:
    RUN_INTEGRATION_TESTS=1 pytest tests/integration/test_proveedores_reales.py

Requiere variables de entorno configuradas en .env para cada proveedor.
"""

from __future__ import annotations

import os

import pytest

from herramientas.api_client import (
    AnthropicClient,
    GeminiClient,
    KimiClient,
    OllamaClient,
    OpenAIClient,
    VllmClient,
    crear_cliente_llm,
)

pytestmark = pytest.mark.skipif(
    not os.getenv("RUN_INTEGRATION_TESTS"),
    reason="Tests de integración desactivados. Actívalos con RUN_INTEGRATION_TESTS=1.",
)


@pytest.mark.asyncio
async def test_kimi_generate() -> None:
    client = KimiClient()
    resp = await client.generate("Eres un asistente breve.", "Di 'hola' y nada más.")
    assert resp.texto
    assert resp.tokens_total > 0
    assert resp.proveedor == "kimi"


@pytest.mark.asyncio
async def test_openai_generate() -> None:
    client = OpenAIClient()
    resp = await client.generate("Eres un asistente breve.", "Di 'hola' y nada más.")
    assert resp.texto
    assert resp.tokens_total > 0


@pytest.mark.asyncio
async def test_anthropic_generate() -> None:
    client = AnthropicClient()
    resp = await client.generate("Eres un asistente breve.", "Di 'hola' y nada más.")
    assert resp.texto
    assert resp.tokens_total > 0


@pytest.mark.asyncio
async def test_gemini_generate() -> None:
    client = GeminiClient()
    resp = await client.generate("Eres un asistente breve.", "Di 'hola' y nada más.")
    assert resp.texto
    assert resp.tokens_total > 0


@pytest.mark.asyncio
async def test_ollama_generate() -> None:
    client = OllamaClient()
    resp = await client.generate("Eres un asistente breve.", "Di 'hola' y nada más.")
    assert resp.texto


@pytest.mark.asyncio
async def test_vllm_generate() -> None:
    client = VllmClient()
    resp = await client.generate("Eres un asistente breve.", "Di 'hola' y nada más.")
    assert resp.texto


@pytest.mark.asyncio
async def test_kimi_tool_calling() -> None:
    client = KimiClient()
    resp = await client.llamar_llm_nativo(
        mensajes=[
            {"role": "system", "content": "Puedes llamar herramientas."},
            {"role": "user", "content": "Busca información sobre magia."},
        ],
        esquema_tools=[
            {
                "type": "function",
                "function": {
                    "name": "search_lore",
                    "description": "Busca en el lore.",
                    "parameters": {
                        "type": "object",
                        "properties": {"consulta": {"type": "string"}},
                        "required": ["consulta"],
                    },
                },
            }
        ],
    )
    assert resp.tool_calls or resp.texto


def test_crear_cliente_llm_por_env() -> None:
    proveedor = os.getenv("LLM_PROVIDER", "mock")
    client = crear_cliente_llm(proveedor)
    assert client is not None
