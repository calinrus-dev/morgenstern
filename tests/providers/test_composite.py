"""Tests para CompositeLLMClient."""

from typing import Any

import httpx
import pytest

from herramientas.providers import CompositeLLMClient, MockLLMClient, RespuestaLLM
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
async def test_composite_llm_no_usa_fallback_si_presupuesto_agotado() -> None:
    primario = FailingLLMClient(BudgetExceededError(10.0, 10.0))
    fallback = MockLLMClient(respuesta_fija="no debería usarse")
    composite = CompositeLLMClient(primario=primario, fallback=fallback)

    with pytest.raises(BudgetExceededError, match="LLM_DAILY_BUDGET_LIMIT"):
        await composite.generate("system", "user")
