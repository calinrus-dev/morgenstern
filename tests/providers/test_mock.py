"""Tests para MockLLMClient."""

import pytest

from herramientas.providers import MockLLMClient, RespuestaLLM


@pytest.mark.asyncio
async def test_mock_llm_client_returns_text_and_tokens() -> None:
    client = MockLLMClient(respuesta_fija="Capítulo de prueba.")
    resp = await client.generate("system", "user prompt")

    assert isinstance(resp, RespuestaLLM)
    assert resp.texto == "Capítulo de prueba."
    assert resp.modelo == "mock"
    assert resp.tokens_entrada > 0
    assert resp.tokens_salida > 0


@pytest.mark.asyncio
async def test_mock_llm_client_stream() -> None:
    client = MockLLMClient(respuesta_fija="Hola mundo")
    tokens = [t async for t in client.generate_stream("system", "user")]
    assert "".join(tokens) == "Hola mundo "


@pytest.mark.asyncio
async def test_mock_llm_client_llamar_llm_nativo_incluye_tool_calls() -> None:
    client = MockLLMClient(
        respuesta_fija="ok",
        tool_calls=[{"id": "1", "function": {"name": "test", "arguments": "{}"}}],
    )
    resp = await client.llamar_llm_nativo([{"role": "user", "content": "hola"}])
    assert resp.tool_calls[0]["function"]["name"] == "test"
