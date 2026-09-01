"""MORGENSTERN — Cliente compuesto primario + fallback."""

from __future__ import annotations

from collections.abc import AsyncIterator

import httpx
from anthropic import (
    APIConnectionError as AnthropicAPIConnectionError,
)
from anthropic import (
    APIError as AnthropicAPIError,
)
from anthropic import (
    AuthenticationError as AnthropicAuthenticationError,
)
from anthropic import (
    RateLimitError as AnthropicRateLimitError,
)
from openai import (
    APIConnectionError,
    APIError,
    AuthenticationError,
    RateLimitError,
)

from herramientas.providers.base import LLMClient, RespuestaLLM, logger


class CompositeLLMClient(LLMClient):
    """Cliente compuesto que reintenta en el primario y conmuta al fallback por llamada."""

    def __init__(self, primario: LLMClient, fallback: LLMClient) -> None:
        super().__init__()
        self.primario = primario
        self.fallback = fallback
        self.proveedor = (
            f"{getattr(primario, 'proveedor', 'desconocido')}"
            f"+{getattr(fallback, 'proveedor', 'desconocido')}"
        )

    async def aclose(self) -> None:
        """Cierra los clientes primario y fallback."""
        for cliente in (self.primario, self.fallback):
            cerrar = getattr(cliente, "aclose", None)
            if cerrar is not None:
                await cerrar()

    async def generate(self, system_prompt: str, user_prompt: str) -> RespuestaLLM:
        try:
            return await self.primario.generate(system_prompt, user_prompt)
        except Exception as exc:
            if self._es_fallo_recuperable(exc):
                logger.warning(
                    "LLM primario (%s) falló: %s. Conmutando a fallback (%s).",
                    getattr(self.primario, "proveedor", "desconocido"),
                    exc,
                    getattr(self.fallback, "proveedor", "desconocido"),
                )
                return await self.fallback.generate(system_prompt, user_prompt)
            raise

    async def generate_stream(
        self, system_prompt: str, user_prompt: str
    ) -> AsyncIterator[str]:
        """Emite tokens del primario; el fallback solo actúa si falla ANTES del primer chunk.

        Semántica anti-duplicación: si el primario ya emitió ≥1 chunk y luego
        falla, NO se invoca el fallback. Regenerar desde cero concatenaría la
        respuesta completa del fallback tras un prefijo parcial, produciendo
        texto duplicado/corrupto. En ese caso el error se propaga tras lo ya
        emitido y el consumidor decide si reintenta la generación completa.
        """
        emitidos = 0
        try:
            async for token in self.primario.generate_stream(system_prompt, user_prompt):
                emitidos += 1
                yield token
        except Exception as exc:
            if emitidos > 0:
                logger.warning(
                    "Stream primario (%s) falló tras %d chunks: %s. "
                    "No se conmuta a fallback para evitar duplicar contenido.",
                    getattr(self.primario, "proveedor", "desconocido"),
                    emitidos,
                    exc,
                )
                raise
            if self._es_fallo_recuperable(exc):
                logger.warning(
                    "Stream primario (%s) falló antes del primer chunk: %s. "
                    "Conmutando a fallback (%s).",
                    getattr(self.primario, "proveedor", "desconocido"),
                    exc,
                    getattr(self.fallback, "proveedor", "desconocido"),
                )
                async for token in self.fallback.generate_stream(system_prompt, user_prompt):
                    yield token
            else:
                raise

    async def llamar_llm_nativo(
        self,
        mensajes: list[dict[str, object]],
        esquema_tools: list[dict[str, object]] | None = None,
    ) -> RespuestaLLM:
        try:
            return await self.primario.llamar_llm_nativo(mensajes, esquema_tools)
        except Exception as exc:
            if self._es_fallo_recuperable(exc):
                logger.warning(
                    "LLM nativo primario (%s) falló: %s. Conmutando a fallback (%s).",
                    getattr(self.primario, "proveedor", "desconocido"),
                    exc,
                    getattr(self.fallback, "proveedor", "desconocido"),
                )
                return await self.fallback.llamar_llm_nativo(mensajes, esquema_tools)
            raise

    @staticmethod
    def _es_fallo_recuperable(exc: BaseException) -> bool:
        """Determina si un error justifica fallback al proveedor local."""
        from herramientas.services import BudgetExceededError

        if isinstance(exc, BudgetExceededError):
            return False
        if CompositeLLMClient._check_openai(exc):
            return True
        if CompositeLLMClient._check_anthropic(exc):
            return True
        return CompositeLLMClient._check_transport_or_runtime(exc)

    @staticmethod
    def _check_openai(exc: BaseException) -> bool:
        if isinstance(exc, AuthenticationError):
            return False
        if isinstance(exc, (RateLimitError, APIConnectionError)):
            return True
        if isinstance(exc, APIError):
            status = getattr(exc, "status_code", None) or getattr(exc, "status", None)
            return isinstance(status, int) and (status >= 500 or status == 429)
        return False

    @staticmethod
    def _check_anthropic(exc: BaseException) -> bool:
        if isinstance(exc, AnthropicAuthenticationError):
            return False
        if isinstance(exc, (AnthropicRateLimitError, AnthropicAPIConnectionError)):
            return True
        if isinstance(exc, AnthropicAPIError):
            status = getattr(exc, "status_code", None) or getattr(exc, "status", None)
            return isinstance(status, int) and (status >= 500 or status == 429)
        return False

    @staticmethod
    def _check_transport_or_runtime(exc: BaseException) -> bool:
        if isinstance(exc, (httpx.HTTPError, TimeoutError, ConnectionError)):
            return True
        if isinstance(exc, RuntimeError):
            mensaje = str(exc).lower()
            return any(
                palabra in mensaje
                for palabra in ("error de api", "timeout", "connection", "rate limit")
            )
        return False
