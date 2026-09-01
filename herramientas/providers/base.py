"""MORGENSTERN — Base común para proveedores de LLM.

Contiene el DTO de respuesta, la clase abstracta LLMClient y utilidades
compartidas (reintentos, extracción de pensamiento, helpers de errores).
"""

from __future__ import annotations

import asyncio
import logging
import os
import re
from abc import ABC, abstractmethod
from collections.abc import AsyncIterator, Callable
from typing import Any

import httpx
from tenacity import (
    AsyncRetrying,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential,
    wait_random,
)

logger = logging.getLogger("morgenstern.providers")


def _es_error_transitorio_openai(exc: BaseException) -> bool:
    """Determina si un error de OpenAI merece reintento."""
    from openai import APIConnectionError, APIError, RateLimitError

    if isinstance(exc, (RateLimitError, APIConnectionError)):
        return True
    if isinstance(exc, APIError):
        status = getattr(exc, "status_code", None) or getattr(exc, "status", None)
        if isinstance(status, int) and status >= 500:
            return True
    return False


def _es_error_transitorio_anthropic(exc: BaseException) -> bool:
    """Determina si un error de Anthropic merece reintento."""
    from anthropic import APIConnectionError, APIError, RateLimitError

    if isinstance(exc, (RateLimitError, APIConnectionError)):
        return True
    if isinstance(exc, APIError):
        status = getattr(exc, "status_code", None) or getattr(exc, "status", None)
        if isinstance(status, int) and status >= 500:
            return True
    return False


def _es_error_transitorio_httpx(exc: BaseException) -> bool:
    """Determina si un error de httpx merece reintento."""
    if isinstance(exc, (httpx.ConnectError, httpx.TimeoutException, httpx.NetworkError)):
        return True
    if isinstance(exc, httpx.HTTPStatusError):
        status = exc.response.status_code
        return status >= 500 or status == 429
    return False


def _local_fallback_habilitado() -> bool:
    """Indica si el fallback a proveedor local está activado explícitamente."""
    return os.getenv("LLM_LOCAL_FALLBACK_ENABLED", "").lower() == "true"


_THINK_RE = re.compile(r"<think>(.*?)</think>", re.DOTALL)


def _extraer_pensamiento_texto(texto: str) -> tuple[str, str | None]:
    """Separa el bloque <think> del texto final cuando no hay reasoning_content nativo."""
    match = _THINK_RE.search(texto)
    if not match:
        return texto, None
    pensamiento = match.group(1).strip()
    texto_limpio = _THINK_RE.sub("", texto).strip()
    return texto_limpio, pensamiento or None


def _retry_policy_unificado(
    max_retries: int,
    predicate: Callable[[BaseException], bool],
    backoff_multiplier: float = 2.0,
    backoff_min: float = 1.0,
    backoff_max: float = 60.0,
) -> AsyncRetrying:
    """Política de reintentos con backoff exponencial + jitter."""
    return AsyncRetrying(
        stop=stop_after_attempt(max_retries),
        wait=wait_exponential(multiplier=backoff_multiplier, min=backoff_min, max=backoff_max)
        + wait_random(0, 1),
        retry=retry_if_exception(predicate),
        reraise=True,
    )


class RespuestaLLM:
    """Respuesta normalizada de cualquier proveedor de LLM."""

    def __init__(
        self,
        texto: str,
        tokens_entrada: int,
        tokens_salida: int,
        modelo: str,
        proveedor: str = "",
        tool_calls: list[dict[str, Any]] | None = None,
        pensamiento: str | None = None,
        tokens_razonamiento: int | None = None,
    ):
        self.texto = texto
        self.tokens_entrada = tokens_entrada
        self.tokens_salida = tokens_salida
        self.modelo = modelo
        self.proveedor = proveedor
        self.tool_calls = tool_calls or []
        self.pensamiento = pensamiento
        self.tokens_razonamiento = tokens_razonamiento or 0

    @property
    def tokens_total(self) -> int:
        """Total de tokens consumidos en la llamada (entrada + salida)."""
        return self.tokens_entrada + self.tokens_salida

    @property
    def tokens_salida_efectivos(self) -> int:
        """Tokens de salida incluyendo la cadena de razonamiento si existe."""
        return self.tokens_salida + self.tokens_razonamiento


class LLMClient(ABC):
    proveedor: str

    def __init__(self) -> None:
        from herramientas.services import BudgetGuard, RateLimiter

        self._budget_guard = BudgetGuard()
        self._rate_limiter = RateLimiter()

    def _verificar_presupuesto_previo(self) -> None:
        """Rechaza la llamada ANTES de gastar si el límite diario ya está agotado.

        Verificación conservadora previa a la llamada a la API: no estima
        tokens, solo comprueba el gasto acumulado del día. Si no hay
        ``LLM_DAILY_BUDGET_LIMIT`` configurado es un no-op inmediato.
        """
        if getattr(self, "proveedor", None) == "mock":
            return
        self._budget_guard.verificar_presupuesto()

    async def aclose(self) -> None:
        """Cierra los recursos de red retenidos por el cliente.

        No-op por defecto; los clientes con conexiones persistentes
        (httpx, AsyncOpenAI, AsyncAnthropic...) lo sobrescriben.
        """
        logger.debug("aclose() sin recursos que cerrar en %s", type(self).__name__)

    async def __aenter__(self) -> LLMClient:
        return self

    async def __aexit__(self, exc_type: object, exc: object, tb: object) -> None:
        await self.aclose()

    def _registrar_coste(self, respuesta: RespuestaLLM) -> None:
        """Registra el coste de una llamada y frena si se supera el presupuesto diario."""
        if respuesta.proveedor == "mock":
            return
        self._rate_limiter.record_output(respuesta.tokens_salida_efectivos)
        estado = self._budget_guard.registrar_llamada(
            proveedor=respuesta.proveedor,
            modelo=respuesta.modelo,
            tokens_in=respuesta.tokens_entrada,
            tokens_out=respuesta.tokens_salida,
            tokens_reasoning=respuesta.tokens_razonamiento,
        )
        logger.debug(
            "Coste acumulado hoy: $%.4f/%s USD",
            estado["gastado_usd"],
            estado["limite_usd"] or "∞",
        )

    async def _registrar_coste_async(self, respuesta: RespuestaLLM) -> None:
        """Variante async de :meth:`_registrar_coste` que no bloquea el event loop.

        ``_registrar_coste`` adquiere un filelock (hasta 10 s) y puede hacer
        ``time.sleep`` en reintentos; llamarlo directamente desde ``generate()``
        congelaría el loop bajo contención, así que se delega a un hilo.
        """
        await asyncio.to_thread(self._registrar_coste, respuesta)

    async def _aplicar_rate_limit(self, system_prompt: str, user_prompt: str) -> None:
        """Espera si se superan los límites de RPM/TPM configurados."""
        if getattr(self, "proveedor", None) == "mock":
            return
        self._verificar_presupuesto_previo()
        tokens_in = (len(system_prompt.encode("utf-8")) + len(user_prompt.encode("utf-8"))) // 4
        await self._rate_limiter.acquire(tokens_in)

    async def _aplicar_rate_limit_mensajes(
        self, mensajes: list[dict[str, Any]]
    ) -> None:
        """Espera si se superan los límites de RPM/TPM para tool calling."""
        if getattr(self, "proveedor", None) == "mock":
            return
        self._verificar_presupuesto_previo()
        total = sum(len(str(m.get("content", "")).encode("utf-8")) for m in mensajes)
        await self._rate_limiter.acquire(total // 4)

    @abstractmethod
    async def generate(self, system_prompt: str, user_prompt: str) -> RespuestaLLM:
        """Envía el prompt y devuelve texto + métricas de uso reales."""
        ...

    async def generate_stream(
        self,
        system_prompt: str,
        user_prompt: str,
    ) -> AsyncIterator[str]:
        """Generador asíncrono de tokens de texto.

        Los clientes que no lo implementen deben usar el fallback basado en
        :meth:`generate`.
        """
        respuesta = await self.generate(system_prompt, user_prompt)
        texto = respuesta.texto or ""
        for palabra in texto.split(" "):
            yield palabra + " "

    async def llamar_llm_nativo(
        self,
        mensajes: list[dict[str, Any]],
        esquema_tools: list[dict[str, Any]] | None = None,
    ) -> RespuestaLLM:
        """
        Fallback por defecto para clientes que no implementan tool calling nativo.

        Convierte los mensajes a un único prompt de texto y delega en ``generate``.
        """
        system_prompt = ""
        user_prompt_lines: list[str] = []
        for mensaje in mensajes:
            role = mensaje.get("role", "user")
            content = mensaje.get("content", "")
            if role == "system":
                system_prompt = str(content)
            elif role == "tool":
                user_prompt_lines.append(f"Resultado de herramienta: {content}")
            else:
                user_prompt_lines.append(str(content))
        return await self.generate(system_prompt, "\n\n".join(user_prompt_lines))


def _extraer_tokens_razonamiento(uso: object, pensamiento: str | None) -> int:
    """Intenta obtener los tokens de razonamiento del objeto usage.

    Algunos proveedores (DeepSeek, Kimi reasoning) exponen
    ``completion_tokens_details.reasoning_tokens`` u otros campos similares.
    Si no hay dato nativo, estima por palabras del bloque ``<think>``.
    """
    if uso is None:
        return 0
    detalles = getattr(uso, "completion_tokens_details", None)
    if detalles:
        razonamiento = getattr(detalles, "reasoning_tokens", None)
        if isinstance(razonamiento, int):
            return razonamiento
    for attr in ("reasoning_tokens", "reasoning_completion_tokens"):
        val = getattr(uso, attr, None)
        if isinstance(val, int):
            return val
    if pensamiento:
        # Estimación conservadora: ~0.75 token por palabra.
        return int(len(pensamiento.split()) * 0.75)
    return 0
