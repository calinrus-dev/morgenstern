"""Tests de auditoría — Bugs C y D: cierre de clientes HTTP y atributo proveedor."""

from __future__ import annotations

import types
from unittest.mock import AsyncMock, MagicMock

import pytest

from herramientas.providers import (
    AnthropicClient,
    CompositeLLMClient,
    MockLLMClient,
    OllamaClient,
    OpenAIClient,
)


def test_mock_client_tiene_proveedor() -> None:
    assert MockLLMClient().proveedor == "mock"


def test_ollama_client_tiene_proveedor() -> None:
    assert OllamaClient().proveedor == "ollama"


def test_composite_client_tiene_proveedor() -> None:
    composite = CompositeLLMClient(primario=MockLLMClient(), fallback=MockLLMClient())
    assert composite.proveedor == "mock+mock"


@pytest.mark.asyncio
async def test_aclose_openai_cierra_cliente_subyacente() -> None:
    client = OpenAIClient(api_key="fake")
    client._client = MagicMock()
    client._client.close = AsyncMock()

    await client.aclose()

    client._client.close.assert_awaited_once()


@pytest.mark.asyncio
async def test_aclose_ollama_cierra_cliente_httpx() -> None:
    client = OllamaClient()
    client._client = MagicMock()
    client._client.aclose = AsyncMock()

    await client.aclose()

    client._client.aclose.assert_awaited_once()


@pytest.mark.asyncio
async def test_aclose_anthropic_cierra_cliente_subyacente(
    fake_anthropic: types.ModuleType,
) -> None:
    client = AnthropicClient(api_key="fake")
    client._client = MagicMock()
    client._client.close = AsyncMock()

    await client.aclose()

    client._client.close.assert_awaited_once()


@pytest.mark.asyncio
async def test_aclose_composite_cierra_primario_y_fallback() -> None:
    primario = MockLLMClient()
    fallback = MockLLMClient()
    primario.aclose = AsyncMock()  # type: ignore[method-assign]
    fallback.aclose = AsyncMock()  # type: ignore[method-assign]
    composite = CompositeLLMClient(primario=primario, fallback=fallback)

    await composite.aclose()

    primario.aclose.assert_awaited_once()
    fallback.aclose.assert_awaited_once()


@pytest.mark.asyncio
async def test_context_manager_async_cierra_al_salir() -> None:
    client = OpenAIClient(api_key="fake")
    client._client = MagicMock()
    client._client.close = AsyncMock()

    async with client as abierto:
        assert abierto is client

    client._client.close.assert_awaited_once()


@pytest.mark.asyncio
async def test_aclose_mock_es_noop() -> None:
    await MockLLMClient().aclose()
