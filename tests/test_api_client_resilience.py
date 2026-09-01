"""Tests de resiliencia de red y fallback transparente de LLM."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest

from herramientas.providers import (
    CompositeLLMClient,
    MockLLMClient,
    OllamaClient,
    RespuestaLLM,
)
from herramientas.services import BudgetExceededError


class FailingLLMClient(MockLLMClient):
    """Cliente simulado que falla siempre con un error recuperable."""

    def __init__(self, exc: Exception) -> None:
        super().__init__()
        self.exc = exc

    async def generate(self, system_prompt: str, user_prompt: str) -> RespuestaLLM:
        raise self.exc

    async def llamar_llm_nativo(
        self,
        mensajes: list[dict[str, Any]],
        esquema_tools: list[dict[str, Any]] | None = None,
    ) -> RespuestaLLM:
        raise self.exc


@pytest.mark.asyncio
async def test_composite_llm_falla_a_fallback_con_error_http() -> None:
    primario = FailingLLMClient(httpx.ConnectError("No route to host"))
    fallback = MockLLMClient(respuesta_fija="respuesta fallback")
    composite = CompositeLLMClient(primario=primario, fallback=fallback)

    respuesta = await composite.generate("system", "user")
    assert respuesta.texto == "respuesta fallback"
    assert respuesta.proveedor == "mock"


@pytest.mark.asyncio
async def test_composite_llm_nativo_falla_a_fallback() -> None:
    primario = FailingLLMClient(httpx.TimeoutException("timeout"))
    fallback = MockLLMClient(respuesta_fija="fallback nativo")
    composite = CompositeLLMClient(primario=primario, fallback=fallback)

    respuesta = await composite.llamar_llm_nativo([{"role": "user", "content": "hola"}])
    assert respuesta.texto == "fallback nativo"


@pytest.mark.asyncio
async def test_composite_no_usa_fallback_si_error_no_recuperable() -> None:
    primario = FailingLLMClient(ValueError("Configuración inválida"))
    fallback = MockLLMClient(respuesta_fija="no debería usarse")
    composite = CompositeLLMClient(primario=primario, fallback=fallback)

    with pytest.raises(ValueError, match="Configuración inválida"):
        await composite.generate("system", "user")


@pytest.mark.asyncio
async def test_composite_stream_falla_a_fallback() -> None:
    class StreamFailing(MockLLMClient):
        async def generate_stream(self, system_prompt: str, user_prompt: str) -> Any:
            raise httpx.ConnectError("primary stream down")
            yield ""  # noqa: F704

    fallback = MockLLMClient(respuesta_fija="stream ok")
    composite = CompositeLLMClient(primario=StreamFailing(), fallback=fallback)

    tokens = [t async for t in composite.generate_stream("system", "user")]
    assert "stream" in "".join(tokens).lower()


@pytest.mark.asyncio
async def test_ollama_client_reintenta_y_recupera() -> None:
    cliente = OllamaClient(base_url="http://test", model="test-model", max_retries=3)

    class FakeResponse:
        def raise_for_status(self) -> None:
            pass

        def json(self) -> dict[str, Any]:
            return {"message": {"content": "respuesta tras reintentos"}}

    fallos = [httpx.ConnectError("fallo 1"), httpx.ConnectError("fallo 2")]
    cliente._client.post = AsyncMock(side_effect=[*fallos, FakeResponse()])  # type: ignore[method-assign]

    respuesta = await cliente.generate("system", "user")
    assert respuesta.texto == "respuesta tras reintentos"
    assert cliente._client.post.call_count == 3


@pytest.mark.asyncio
async def test_ollama_client_agota_reintentos() -> None:
    cliente = OllamaClient(base_url="http://test", model="test-model", max_retries=2)
    cliente._client.post = AsyncMock(side_effect=httpx.ConnectError("siempre falla"))  # type: ignore[method-assign]

    with pytest.raises(httpx.ConnectError):
        await cliente.generate("system", "user")
    assert cliente._client.post.call_count == 2


@pytest.mark.asyncio
async def test_composite_llm_falla_a_fallback_con_rate_limit_openai() -> None:
    openai = pytest.importorskip("openai")
    response = MagicMock()
    response.status_code = 429
    primario = FailingLLMClient(openai.RateLimitError("rate limit", response=response, body=None))
    fallback = MockLLMClient(respuesta_fija="respuesta fallback")
    composite = CompositeLLMClient(primario=primario, fallback=fallback)

    respuesta = await composite.generate("system", "user")
    assert respuesta.texto == "respuesta fallback"


@pytest.mark.asyncio
async def test_composite_llm_no_usa_fallback_si_autenticacion_falla() -> None:
    openai = pytest.importorskip("openai")
    response = MagicMock()
    response.status_code = 401
    primario = FailingLLMClient(
        openai.AuthenticationError("auth failed", response=response, body=None)
    )
    fallback = MockLLMClient(respuesta_fija="no debería usarse")
    composite = CompositeLLMClient(primario=primario, fallback=fallback)

    with pytest.raises(openai.AuthenticationError, match="auth failed"):
        await composite.generate("system", "user")


@pytest.mark.asyncio
async def test_composite_llm_no_usa_fallback_si_presupuesto_agotado() -> None:
    primario = FailingLLMClient(BudgetExceededError(10.0, 10.0))
    fallback = MockLLMClient(respuesta_fija="no debería usarse")
    composite = CompositeLLMClient(primario=primario, fallback=fallback)

    with pytest.raises(BudgetExceededError, match="LLM_DAILY_BUDGET_LIMIT"):
        await composite.generate("system", "user")
