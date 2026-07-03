"""
MORGENSTERN — Cliente unificado de LLM

Abstrae el proveedor de API (Kimi/Moonshot, OpenAI, Anthropic, Google Gemini)
detrás de una única interfaz asíncrona. Por defecto la factoría opera con Kimi,
cuya API es compatible con OpenAI.

Los reintentos se configuran en tiempo de ejecución (no al importar el módulo)
para respetar las variables de entorno y los parámetros del constructor.
"""

from __future__ import annotations

import json
import logging
import os
import re
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

import httpx
from dotenv import load_dotenv
from tenacity import (
    AsyncRetrying,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential,
    wait_random,
)

load_dotenv()

logger = logging.getLogger("morgenstern.api_client")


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
    predicate: Any,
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
    ):
        self.texto = texto
        self.tokens_entrada = tokens_entrada
        self.tokens_salida = tokens_salida
        self.modelo = modelo
        self.proveedor = proveedor
        self.tool_calls = tool_calls or []
        self.pensamiento = pensamiento

    @property
    def tokens_total(self) -> int:
        """Total de tokens consumidos en la llamada (entrada + salida)."""
        return self.tokens_entrada + self.tokens_salida


class LLMClient(ABC):
    proveedor: str

    def __init__(self) -> None:
        from herramientas.services.budget_guard import BudgetGuard

        self._budget_guard = BudgetGuard()

    def _registrar_coste(self, respuesta: RespuestaLLM) -> None:
        """Registra el coste de una llamada y frena si se supera el presupuesto diario."""
        if respuesta.proveedor == "mock":
            return
        estado = self._budget_guard.registrar_llamada(
            proveedor=respuesta.proveedor,
            modelo=respuesta.modelo,
            tokens_in=respuesta.tokens_entrada,
            tokens_out=respuesta.tokens_salida,
        )
        logger = logging.getLogger("morgenstern.api_client")
        logger.debug(
            "Coste acumulado hoy: $%.4f/%s USD",
            estado["gastado_usd"],
            estado["limite_usd"] or "∞",
        )

    @abstractmethod
    async def generate(self, system_prompt: str, user_prompt: str) -> RespuestaLLM:
        """Envía el prompt y devuelve texto + métricas de uso reales."""
        ...

    async def generate_stream(
        self,
        system_prompt: str,
        user_prompt: str,
    ) -> Any:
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


class _OpenAICompatibleClient(LLMClient):
    """Base para clientes con la SDK de OpenAI (Kimi, OpenAI, compatibles)."""

    _backoff_multiplier = float(os.getenv("LLM_RETRY_BACKOFF", "2.0"))
    _backoff_min = 2
    _backoff_max = 60

    def __init__(
        self,
        api_key: str | None,
        base_url: str | None,
        model: str,
        temperature: float,
        max_tokens: int,
        timeout: float,
        max_retries: int,
        rate_limit_error_cls: type[BaseException],
        api_error_cls: type[BaseException],
        api_connection_error_cls: type[BaseException],
        proveedor: str,
        extra_headers: dict[str, str] | None = None,
    ):
        super().__init__()
        from openai import AsyncOpenAI

        self._RateLimitError: type[BaseException] = rate_limit_error_cls
        self._APIError: type[BaseException] = api_error_cls
        self._APIConnectionError: type[BaseException] = api_connection_error_cls

        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.timeout = timeout
        self.max_retries = max_retries
        self.proveedor = proveedor
        self.api_key = api_key
        self.base_url = base_url

        client_kwargs: dict[str, Any] = {
            "api_key": api_key,
            "base_url": base_url,
            "timeout": self.timeout,
        }
        if extra_headers:
            client_kwargs["default_headers"] = extra_headers
        self._client = AsyncOpenAI(**client_kwargs)

    def _retry_policy(self) -> AsyncRetrying:
        """Devuelve la política de reintentos evaluada en tiempo de ejecución."""
        return _retry_policy_unificado(
            max_retries=self.max_retries,
            predicate=_es_error_transitorio_openai,
            backoff_multiplier=self._backoff_multiplier,
            backoff_min=self._backoff_min,
            backoff_max=self._backoff_max,
        )

    async def _do_generate(self, system_prompt: str, user_prompt: str) -> RespuestaLLM:
        response = await self._client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=self.temperature,
            max_tokens=self.max_tokens,
        )
        return self._respuesta_desde_openai(response)

    async def generate(self, system_prompt: str, user_prompt: str) -> RespuestaLLM:
        async for attempt in self._retry_policy():
            with attempt:
                respuesta = await self._do_generate(system_prompt, user_prompt)
                self._registrar_coste(respuesta)
                return respuesta
        # Nunca se alcanza; tenacity relanza la última excepción.
        raise RuntimeError("El retryer no devolvió resultado.")

    async def generate_stream(
        self,
        system_prompt: str,
        user_prompt: str,
    ) -> Any:
        """Emite tokens de contenido conforme llegan de la API."""
        async for attempt in self._retry_policy():
            with attempt:
                response = await self._client.chat.completions.create(
                    model=self.model,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    temperature=self.temperature,
                    max_tokens=self.max_tokens,
                    stream=True,
                )
                break
        async for chunk in response:
            delta = chunk.choices[0].delta.content
            if delta:
                yield delta

    async def llamar_llm_nativo(
        self,
        mensajes: list[dict[str, Any]],
        esquema_tools: list[dict[str, Any]] | None = None,
    ) -> RespuestaLLM:
        """Inyecta de forma nativa la especificación de herramientas según el proveedor."""
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": mensajes,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
        }
        if esquema_tools and self.proveedor in {"openai", "kimi"}:
            payload["tools"] = esquema_tools
            payload["tool_choice"] = "auto"

        async for attempt in self._retry_policy():
            with attempt:
                response = await self._client.chat.completions.create(**payload)
                respuesta = self._respuesta_desde_openai(response)
                self._registrar_coste(respuesta)
                return respuesta
        raise RuntimeError("El retryer no devolvió resultado.")

    def _respuesta_desde_openai(self, response: Any) -> RespuestaLLM:
        """Convierte una respuesta de OpenAI/Kimi al DTO interno."""
        mensaje = response.choices[0].message
        texto = mensaje.content or ""
        pensamiento: str | None = getattr(mensaje, "reasoning_content", None)
        if not pensamiento:
            texto, pensamiento = _extraer_pensamiento_texto(texto)
        tool_calls: list[dict[str, Any]] = []
        raw_tool_calls = getattr(mensaje, "tool_calls", None)
        if raw_tool_calls:
            for tc in raw_tool_calls:
                tool_calls.append(
                    {
                        "id": getattr(tc, "id", ""),
                        "function": {
                            "name": getattr(tc.function, "name", ""),
                            "arguments": getattr(tc.function, "arguments", ""),
                        },
                    }
                )
        uso = response.usage
        return RespuestaLLM(
            texto=texto,
            tokens_entrada=uso.prompt_tokens if uso else 0,
            tokens_salida=uso.completion_tokens if uso else 0,
            modelo=self.model,
            proveedor=self.proveedor,
            tool_calls=tool_calls,
            pensamiento=pensamiento,
        )


def _resolver_base_url_kimi(api_key: str, base_url: str | None) -> str:
    """Selecciona el endpoint correcto según el prefijo de la API key.

    Las keys con prefijo ``sk-kimi-`` son del servicio Kimi Coding y solo
    funcionan contra ``https://api.kimi.com/coding/v1``. Las demás keys de
    Moonshot usan el endpoint clásico ``https://api.moonshot.cn/v1``.
    """
    if base_url:
        return base_url
    if api_key.startswith("sk-kimi-"):
        return "https://api.kimi.com/coding/v1"
    return os.getenv("KIMI_BASE_URL", "https://api.moonshot.cn/v1")


class KimiClient(_OpenAICompatibleClient):
    """
    Cliente para la API de Kimi (Moonshot AI).
    Documentación: https://platform.moonshot.cn/docs
    """

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = "kimi-k2.5",
        temperature: float = 0.72,
        max_tokens: int = 8192,
        timeout: float = 300.0,
        max_retries: int | None = None,
    ):
        from openai import APIConnectionError, APIError, RateLimitError

        api_key = api_key or os.getenv("KIMI_API_KEY")
        if not api_key:
            raise ValueError("Falta KIMI_API_KEY en el entorno.")

        base_url_resuelto = _resolver_base_url_kimi(api_key, base_url)
        modelo_resuelto: str = model or os.getenv("LLM_MODEL") or "kimi-k2.5"

        # Los modelos razonadores de Kimi (kimi-k2.x) exigen temperature=1.
        temp_final = float(os.getenv("LLM_TEMPERATURE", temperature))
        if modelo_resuelto.startswith("kimi-k2"):
            temp_final = 1.0

        super().__init__(
            api_key=api_key,
            base_url=base_url_resuelto,
            model=modelo_resuelto,
            temperature=temp_final,
            max_tokens=int(os.getenv("LLM_MAX_TOKENS", max_tokens)),
            timeout=float(os.getenv("LLM_TIMEOUT_SECONDS", timeout)),
            max_retries=max_retries or int(os.getenv("LLM_MAX_RETRIES", "3")),
            rate_limit_error_cls=RateLimitError,
            api_error_cls=APIError,
            api_connection_error_cls=APIConnectionError,
            proveedor="kimi",
        )


class OpenAIClient(_OpenAICompatibleClient):
    """Cliente alternativo para OpenAI u otra API compatible."""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = "gpt-4o",
        temperature: float = 0.72,
        max_tokens: int = 8192,
        timeout: float = 300.0,
        max_retries: int | None = None,
    ):
        from openai import APIConnectionError, APIError, RateLimitError

        api_key = api_key or os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise ValueError("Falta OPENAI_API_KEY en el entorno.")

        modelo_resuelto: str = model or os.getenv("LLM_MODEL") or "gpt-4o"
        super().__init__(
            api_key=api_key,
            base_url=base_url or os.getenv("OPENAI_BASE_URL"),
            model=modelo_resuelto,
            temperature=float(os.getenv("LLM_TEMPERATURE", temperature)),
            max_tokens=int(os.getenv("LLM_MAX_TOKENS", max_tokens)),
            timeout=float(os.getenv("LLM_TIMEOUT_SECONDS", timeout)),
            max_retries=max_retries or int(os.getenv("LLM_MAX_RETRIES", "3")),
            rate_limit_error_cls=RateLimitError,
            api_error_cls=APIError,
            api_connection_error_cls=APIConnectionError,
            proveedor="openai",
        )


class OpenRouterClient(_OpenAICompatibleClient):
    """Cliente para OpenRouter (compatible OpenAI con enrutado de modelos)."""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str = "https://openrouter.ai/api/v1",
        model: str | None = "anthropic/claude-3.5-sonnet",
        temperature: float = 0.72,
        max_tokens: int = 8192,
        timeout: float = 300.0,
        max_retries: int | None = None,
    ):
        from openai import APIConnectionError, APIError, RateLimitError

        api_key = api_key or os.getenv("OPENROUTER_API_KEY")
        if not api_key:
            raise ValueError("Falta OPENROUTER_API_KEY en el entorno.")

        extra_headers = {
            "HTTP-Referer": os.getenv("OPENROUTER_HTTP_REFERER", ""),
            "X-Title": os.getenv("OPENROUTER_X_TITLE", "MORGENSTERN"),
        }

        modelo_resuelto: str = model or os.getenv("LLM_MODEL") or "anthropic/claude-3.5-sonnet"
        super().__init__(
            api_key=api_key,
            base_url=base_url or os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"),
            model=modelo_resuelto,
            temperature=float(os.getenv("LLM_TEMPERATURE", temperature)),
            max_tokens=int(os.getenv("LLM_MAX_TOKENS", max_tokens)),
            timeout=float(os.getenv("LLM_TIMEOUT_SECONDS", timeout)),
            max_retries=max_retries or int(os.getenv("LLM_MAX_RETRIES", "3")),
            rate_limit_error_cls=RateLimitError,
            api_error_cls=APIError,
            api_connection_error_cls=APIConnectionError,
            proveedor="openrouter",
            extra_headers=extra_headers,
        )


class DeepSeekClient(_OpenAICompatibleClient):
    """Cliente nativo para DeepSeek (API compatible con OpenAI)."""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str = "https://api.deepseek.com",
        model: str | None = "deepseek-chat",
        temperature: float = 0.72,
        max_tokens: int = 8192,
        timeout: float = 300.0,
        max_retries: int | None = None,
    ):
        from openai import APIConnectionError, APIError, RateLimitError

        api_key = api_key or os.getenv("DEEPSEEK_API_KEY")
        if not api_key:
            raise ValueError("Falta DEEPSEEK_API_KEY en el entorno.")

        modelo_resuelto: str = model or os.getenv("LLM_MODEL") or "deepseek-chat"
        super().__init__(
            api_key=api_key,
            base_url=base_url or os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
            model=modelo_resuelto,
            temperature=float(os.getenv("LLM_TEMPERATURE", temperature)),
            max_tokens=int(os.getenv("LLM_MAX_TOKENS", max_tokens)),
            timeout=float(os.getenv("LLM_TIMEOUT_SECONDS", timeout)),
            max_retries=max_retries or int(os.getenv("LLM_MAX_RETRIES", "3")),
            rate_limit_error_cls=RateLimitError,
            api_error_cls=APIError,
            api_connection_error_cls=APIConnectionError,
            proveedor="deepseek",
        )


class GrokClient(_OpenAICompatibleClient):
    """Cliente nativo para xAI Grok (API compatible con OpenAI)."""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str = "https://api.x.ai/v1",
        model: str | None = "grok-2-1212",
        temperature: float = 0.72,
        max_tokens: int = 8192,
        timeout: float = 300.0,
        max_retries: int | None = None,
    ):
        from openai import APIConnectionError, APIError, RateLimitError

        api_key = api_key or os.getenv("GROK_API_KEY") or os.getenv("XAI_API_KEY")
        if not api_key:
            raise ValueError("Falta GROK_API_KEY o XAI_API_KEY en el entorno.")

        modelo_resuelto: str = model or os.getenv("LLM_MODEL") or "grok-2-1212"
        super().__init__(
            api_key=api_key,
            base_url=base_url or os.getenv("GROK_BASE_URL", "https://api.x.ai/v1"),
            model=modelo_resuelto,
            temperature=float(os.getenv("LLM_TEMPERATURE", temperature)),
            max_tokens=int(os.getenv("LLM_MAX_TOKENS", max_tokens)),
            timeout=float(os.getenv("LLM_TIMEOUT_SECONDS", timeout)),
            max_retries=max_retries or int(os.getenv("LLM_MAX_RETRIES", "3")),
            rate_limit_error_cls=RateLimitError,
            api_error_cls=APIError,
            api_connection_error_cls=APIConnectionError,
            proveedor="grok",
        )


class AnthropicClient(LLMClient):
    """Cliente nativo para la API de Anthropic (Claude)."""

    _backoff_multiplier = float(os.getenv("LLM_RETRY_BACKOFF", "2.0"))
    _backoff_min = 2
    _backoff_max = 60

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = "claude-3-5-sonnet-20241022",
        temperature: float = 0.72,
        max_tokens: int = 8192,
        timeout: float = 300.0,
        max_retries: int | None = None,
    ):
        super().__init__()
        import anthropic
        from anthropic import APIConnectionError, APIError, RateLimitError

        self.proveedor = "anthropic"
        self.model: str = model or os.getenv("LLM_MODEL") or "claude-3-5-sonnet-20241022"
        self.temperature = float(os.getenv("LLM_TEMPERATURE", temperature))
        self.max_tokens = int(os.getenv("LLM_MAX_TOKENS", max_tokens))
        self.timeout = float(os.getenv("LLM_TIMEOUT_SECONDS", timeout))
        self.max_retries = max_retries or int(os.getenv("LLM_MAX_RETRIES", "3"))

        api_key = api_key or os.getenv("ANTHROPIC_API_KEY")
        if not api_key:
            raise ValueError("Falta ANTHROPIC_API_KEY en el entorno.")

        self._RateLimitError: type[BaseException] = RateLimitError
        self._APIError: type[BaseException] = APIError
        self._APIConnectionError: type[BaseException] = APIConnectionError
        self._anthropic = anthropic
        self._client = anthropic.AsyncAnthropic(
            api_key=api_key,
            timeout=self.timeout,
        )

    def _retry_policy(self) -> AsyncRetrying:
        """Devuelve la política de reintentos evaluada en tiempo de ejecución."""
        return _retry_policy_unificado(
            max_retries=self.max_retries,
            predicate=_es_error_transitorio_anthropic,
            backoff_multiplier=self._backoff_multiplier,
            backoff_min=self._backoff_min,
            backoff_max=self._backoff_max,
        )

    async def generate(self, system_prompt: str, user_prompt: str) -> RespuestaLLM:
        return await self.llamar_llm_nativo(
            mensajes=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        )

    async def llamar_llm_nativo(
        self,
        mensajes: list[dict[str, Any]],
        esquema_tools: list[dict[str, Any]] | None = None,
    ) -> RespuestaLLM:
        """Inyecta herramientas en formato nativo de Anthropic."""
        system_prompt, anthropic_messages = self._convertir_mensajes(mensajes)

        kwargs: dict[str, Any] = {
            "model": self.model,
            "messages": anthropic_messages,
            "max_tokens": self.max_tokens,
            "temperature": self.temperature,
        }
        if system_prompt:
            kwargs["system"] = system_prompt
        if esquema_tools:
            kwargs["tools"] = self._traducir_a_formato_anthropic(esquema_tools)
            kwargs["tool_choice"] = {"type": "auto"}

        async for attempt in self._retry_policy():
            with attempt:
                response = await self._client.messages.create(**kwargs)

        texto = ""
        tool_calls: list[dict[str, Any]] = []
        for bloque in response.content:
            tipo = getattr(bloque, "type", "")
            if tipo == "text":
                texto += getattr(bloque, "text", "")
            elif tipo == "tool_use":
                tool_calls.append(
                    {
                        "id": getattr(bloque, "id", ""),
                        "function": {
                            "name": getattr(bloque, "name", ""),
                            "arguments": json.dumps(getattr(bloque, "input", {})),
                        },
                    }
                )

        respuesta = RespuestaLLM(
            texto=texto,
            tokens_entrada=getattr(response.usage, "input_tokens", 0),
            tokens_salida=getattr(response.usage, "output_tokens", 0),
            modelo=self.model,
            proveedor=self.proveedor,
            tool_calls=tool_calls,
        )
        self._registrar_coste(respuesta)
        return respuesta

    def _convertir_mensajes(
        self, mensajes: list[dict[str, Any]]
    ) -> tuple[str, list[dict[str, Any]]]:
        """Separa el system prompt y convierte los mensajes al formato Anthropic."""
        system_parts: list[str] = []
        anthropic_messages: list[dict[str, Any]] = []

        for mensaje in mensajes:
            role = mensaje.get("role", "user")
            content = mensaje.get("content", "")
            if role == "system":
                system_parts.append(str(content))
            elif role == "tool":
                tool_use_id = mensaje.get("tool_call_id", "")
                anthropic_messages.append(
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "tool_result",
                                "tool_use_id": tool_use_id,
                                "content": str(content),
                            }
                        ],
                    }
                )
            elif role in {"user", "assistant"}:
                anthropic_messages.append({"role": role, "content": content})
            else:
                anthropic_messages.append({"role": "user", "content": str(content)})

        return "\n\n".join(system_parts), anthropic_messages

    @staticmethod
    def _traducir_a_formato_anthropic(
        esquema_tools: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Convierte esquemas OpenAI al formato de herramientas de Anthropic."""
        resultado: list[dict[str, Any]] = []
        for tool in esquema_tools:
            if tool.get("type") == "function":
                fn = tool.get("function", {})
                resultado.append(
                    {
                        "name": fn.get("name", ""),
                        "description": fn.get("description", ""),
                        "input_schema": fn.get("parameters", {"type": "object"}),
                    }
                )
            else:
                resultado.append(tool)
        return resultado


class GeminiClient(LLMClient):
    """Cliente nativo para la API de Google Gemini."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = "gemini-1.5-flash",
        temperature: float = 0.72,
        max_tokens: int = 8192,
        timeout: float = 300.0,
        max_retries: int | None = None,
    ):
        super().__init__()
        import google.generativeai as genai

        self.proveedor = "gemini"
        self.model: str = model or os.getenv("LLM_MODEL") or "gemini-1.5-flash"
        self.temperature = float(os.getenv("LLM_TEMPERATURE", temperature))
        self.max_tokens = int(os.getenv("LLM_MAX_TOKENS", max_tokens))
        self.timeout = timeout
        self.max_retries = max_retries or int(os.getenv("LLM_MAX_RETRIES", "3"))

        api_key = api_key or os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise ValueError("Falta GEMINI_API_KEY en el entorno.")

        self._genai = genai
        self._genai.configure(api_key=api_key)
        self._modelo: Any = None

    def _crear_modelo(self, system_instruction: str | None = None) -> Any:
        """Construye el objeto GenerativeModel con system instruction y tools."""
        kwargs: dict[str, Any] = {"model_name": self.model}
        if system_instruction:
            kwargs["system_instruction"] = system_instruction
        return self._genai.GenerativeModel(**kwargs)

    async def generate(self, system_prompt: str, user_prompt: str) -> RespuestaLLM:
        return await self.llamar_llm_nativo(
            mensajes=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        )

    async def llamar_llm_nativo(
        self,
        mensajes: list[dict[str, Any]],
        esquema_tools: list[dict[str, Any]] | None = None,
    ) -> RespuestaLLM:
        """Inyecta herramientas en formato nativo de Gemini."""
        system_instruction, contents = self._convertir_mensajes(mensajes)
        self._modelo = self._crear_modelo(system_instruction)

        tools: list[Any] | None = None
        if esquema_tools:
            tools = self._traducir_a_formato_gemini(esquema_tools)

        generation_config = {
            "temperature": self.temperature,
            "max_output_tokens": self.max_tokens,
        }

        async def _call_gemini() -> Any:
            return self._modelo.generate_content(
                contents=contents,
                generation_config=generation_config,
                tools=tools,
            )

        def _gemini_retryable(exc: BaseException) -> bool:
            return not isinstance(exc, (ValueError, TypeError, KeyError, AttributeError))

        async for attempt in _retry_policy_unificado(
            max_retries=self.max_retries,
            predicate=_gemini_retryable,
        ):
            with attempt:
                response = await _call_gemini()
                break

        texto = ""
        tool_calls: list[dict[str, Any]] = []
        candidate = response.candidates[0]
        for part in candidate.content.parts:
            if hasattr(part, "text") and part.text:
                texto += part.text
            if hasattr(part, "function_call") and part.function_call:
                fc = part.function_call
                args: dict[str, Any] = {}
                raw_args = getattr(fc, "args", None)
                if raw_args is not None:
                    try:
                        args = dict(raw_args)
                    except TypeError:
                        args = {}
                tool_calls.append(
                    {
                        "id": "",
                        "function": {
                            "name": getattr(fc, "name", ""),
                            "arguments": json.dumps(args),
                        },
                    }
                )

        usage = getattr(response, "usage_metadata", None)
        tokens_entrada = getattr(usage, "prompt_token_count", 0) if usage else 0
        tokens_salida = getattr(usage, "candidates_token_count", 0) if usage else 0

        respuesta = RespuestaLLM(
            texto=texto,
            tokens_entrada=tokens_entrada,
            tokens_salida=tokens_salida,
            modelo=self.model,
            proveedor=self.proveedor,
            tool_calls=tool_calls,
        )
        self._registrar_coste(respuesta)
        return respuesta

    def _convertir_mensajes(
        self, mensajes: list[dict[str, Any]]
    ) -> tuple[str | None, list[dict[str, Any]]]:
        """Separa system instruction y convierte mensajes al formato Gemini."""
        system_parts: list[str] = []
        contents: list[dict[str, Any]] = []

        for mensaje in mensajes:
            role = mensaje.get("role", "user")
            content = mensaje.get("content", "")
            if role == "system":
                system_parts.append(str(content))
            elif role == "tool":
                tool_use_id = mensaje.get("tool_call_id", "")
                contents.append(
                    {
                        "role": "user",
                        "parts": [
                            {
                                "function_response": {
                                    "name": "",
                                    "response": {
                                        "tool_use_id": tool_use_id,
                                        "output": str(content),
                                    },
                                }
                            }
                        ],
                    }
                )
            elif role == "assistant":
                contents.append({"role": "model", "parts": [str(content)]})
            else:
                contents.append({"role": "user", "parts": [str(content)]})

        system_instruction = "\n\n".join(system_parts) if system_parts else None
        return system_instruction, contents

    def _traducir_a_formato_gemini(self, esquema_tools: list[dict[str, Any]]) -> list[Any]:
        """Convierte esquemas OpenAI al formato de herramientas de Gemini."""
        declarations: list[Any] = []
        for tool in esquema_tools:
            if tool.get("type") != "function":
                continue
            fn = tool.get("function", {})
            declarations.append(
                self._genai.protos.FunctionDeclaration(
                    name=fn.get("name", ""),
                    description=fn.get("description", ""),
                    parameters=fn.get("parameters", {"type": "object"}),
                )
            )
        if not declarations:
            return []
        return [self._genai.protos.Tool(function_declarations=declarations)]


class OllamaClient(LLMClient):
    """Cliente para modelos locales vía Ollama API."""

    def __init__(
        self,
        base_url: str | None = None,
        model: str | None = None,
        temperature: float = 0.7,
        max_tokens: int = 4096,
        timeout: float = 120.0,
        max_retries: int | None = None,
    ) -> None:
        super().__init__()
        self.base_url = (
            base_url or os.getenv("OLLAMA_BASE_URL", "http://localhost:11434") or ""
        ).rstrip("/")
        self.model = model or os.getenv("OLLAMA_MODEL", "qwen2.5:7b") or "qwen2.5:7b"
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.timeout = timeout
        self.max_retries = max_retries or int(os.getenv("LLM_MAX_RETRIES", "3"))
        self._client = httpx.AsyncClient(timeout=self.timeout)

    def _retry_policy(self) -> AsyncRetrying:
        return _retry_policy_unificado(
            max_retries=self.max_retries,
            predicate=_es_error_transitorio_httpx,
        )

    async def generate(self, system_prompt: str, user_prompt: str) -> RespuestaLLM:
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "stream": False,
            "options": {
                "temperature": self.temperature,
                "num_predict": self.max_tokens,
            },
        }
        async for attempt in self._retry_policy():
            with attempt:
                respuesta = await self._client.post(f"{self.base_url}/api/chat", json=payload)
                respuesta.raise_for_status()
                data = respuesta.json()
                mensaje = data.get("message", {})
                texto = mensaje.get("content", "")
                llm_respuesta = self._respuesta(texto, user_prompt)
                self._registrar_coste(llm_respuesta)
                return llm_respuesta
        raise RuntimeError("El retryer de Ollama no devolvió resultado.")

    async def llamar_llm_nativo(
        self,
        mensajes: list[dict[str, Any]],
        esquema_tools: list[dict[str, Any]] | None = None,
    ) -> RespuestaLLM:
        """Ollama no soporta nativamente nuestro esquema de tools; emulamos."""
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
        if esquema_tools:
            user_prompt_lines.append(
                "Herramientas disponibles: "
                + json.dumps([t["function"]["name"] for t in esquema_tools])
            )
            user_prompt_lines.append("Si usas una herramienta, responde exactamente con TOOL:{...}")
        return await self.generate(system_prompt, "\n\n".join(user_prompt_lines))

    def _respuesta(self, texto: str, user_prompt: str) -> RespuestaLLM:
        return RespuestaLLM(
            texto=texto,
            tokens_entrada=len(user_prompt.encode("utf-8")) // 4,
            tokens_salida=len(texto.encode("utf-8")) // 4,
            modelo=self.model,
            proveedor="ollama",
        )


class VllmClient(_OpenAICompatibleClient):
    """Cliente para servidores vLLM compatibles con OpenAI."""

    def __init__(
        self,
        api_key: str | None = "not-needed",
        base_url: str | None = None,
        model: str | None = None,
        temperature: float = 0.7,
        max_tokens: int = 4096,
        timeout: float = 120.0,
        max_retries: int = 1,
    ) -> None:
        from openai import APIConnectionError, APIError, RateLimitError

        super().__init__(
            api_key=api_key or "not-needed",
            base_url=base_url or os.getenv("VLLM_BASE_URL", "http://localhost:8000/v1"),
            model=model or os.getenv("VLLM_MODEL", "") or "vllm-model",
            temperature=temperature,
            max_tokens=max_tokens,
            timeout=timeout,
            max_retries=max_retries,
            rate_limit_error_cls=RateLimitError,
            api_error_cls=APIError,
            api_connection_error_cls=APIConnectionError,
            proveedor="vllm",
        )


class MockLLMClient(LLMClient):
    """Cliente simulado para tests y dry-runs sin gastar tokens."""

    def __init__(
        self,
        respuesta_fija: str = "Texto simulado del LLM.",
        tool_calls: list[dict[str, Any]] | None = None,
    ):
        super().__init__()
        self.respuesta_fija = respuesta_fija
        self.tool_calls = tool_calls or []

    async def generate(self, system_prompt: str, user_prompt: str) -> RespuestaLLM:
        respuesta = RespuestaLLM(
            texto=self.respuesta_fija,
            tokens_entrada=len(user_prompt.encode("utf-8")) // 4,
            tokens_salida=len(self.respuesta_fija.encode("utf-8")) // 4,
            modelo="mock",
            proveedor="mock",
        )
        self._registrar_coste(respuesta)
        return respuesta

    async def llamar_llm_nativo(
        self,
        mensajes: list[dict[str, Any]],
        esquema_tools: list[dict[str, Any]] | None = None,
    ) -> RespuestaLLM:
        return RespuestaLLM(
            texto=self.respuesta_fija,
            tokens_entrada=(
                sum(len(str(m.get("content", "")).encode("utf-8")) for m in mensajes) // 4
            ),
            tokens_salida=len(self.respuesta_fija.encode("utf-8")) // 4,
            modelo="mock",
            proveedor="mock",
            tool_calls=list(self.tool_calls),
        )


class CompositeLLMClient(LLMClient):
    """Cliente compuesto que reintenta en el primario y conmuta al fallback por llamada."""

    def __init__(self, primario: LLMClient, fallback: LLMClient) -> None:
        super().__init__()
        self.primario = primario
        self.fallback = fallback

    def _delegar_stream(self, client: LLMClient, system_prompt: str, user_prompt: str) -> Any:
        return client.generate_stream(system_prompt, user_prompt)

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

    async def generate_stream(self, system_prompt: str, user_prompt: str) -> Any:
        try:
            async for token in self.primario.generate_stream(system_prompt, user_prompt):
                yield token
        except Exception as exc:
            if self._es_fallo_recuperable(exc):
                logger.warning(
                    "Stream primario (%s) falló: %s. Conmutando a fallback (%s).",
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
        mensajes: list[dict[str, Any]],
        esquema_tools: list[dict[str, Any]] | None = None,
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
        if isinstance(exc, (httpx.HTTPError, TimeoutError, ConnectionError)):
            return True
        if isinstance(exc, RuntimeError):
            mensaje = str(exc).lower()
            return any(
                palabra in mensaje
                for palabra in ("error de api", "timeout", "connection", "rate limit")
            )
        return False


def crear_cliente_llm(proveedor: str | None = None, modelo: str | None = None) -> LLMClient:
    proveedor = (proveedor or os.getenv("LLM_PROVIDER") or "kimi").lower()
    fallback = (os.getenv("LLM_FALLBACK_PROVIDER") or "").lower()

    def _build(nombre: str) -> LLMClient:
        if nombre == "kimi":
            return KimiClient(model=modelo)
        if nombre == "openai":
            return OpenAIClient(model=modelo)
        if nombre == "openrouter":
            return OpenRouterClient(model=modelo)
        if nombre == "deepseek":
            return DeepSeekClient(model=modelo)
        if nombre == "grok":
            return GrokClient(model=modelo)
        if nombre == "anthropic":
            return AnthropicClient(model=modelo)
        if nombre == "gemini":
            return GeminiClient(model=modelo)
        if nombre == "ollama":
            return OllamaClient(model=modelo)
        if nombre == "vllm":
            return VllmClient(model=modelo)
        if nombre == "mock":
            return MockLLMClient()
        raise ValueError(f"Proveedor de LLM no soportado: {nombre}")

    cliente = _build(proveedor)
    if _local_fallback_habilitado() and fallback and fallback != proveedor:
        return CompositeLLMClient(primario=cliente, fallback=_build(fallback))
    if fallback and not _local_fallback_habilitado():
        logger.warning(
            "LLM_FALLBACK_PROVIDER=%s está configurado pero LLM_LOCAL_FALLBACK_ENABLED "
            "no es 'true'; el fallback local está desactivado.",
            fallback,
        )
    return cliente


def cargar_system_prompt(
    modo: str, proyecto: str | None = None, root_dir: Path | None = None
) -> str:
    """
    Carga el system prompt adecuado al modo.
    Prioriza los prompts específicos del proyecto; si no existen, usa los globales.
    """
    mapping = {
        "escritura": "redactor.md",
        "redactor": "redactor.md",
        "reescritura": "redactor.md",
        "auditoria": "auditor_narrativo.md",
        "auditor_narrativo": "auditor_narrativo.md",
        "auditor_formato": "auditor_formato.md",
    }
    archivo = mapping.get(modo, "redactor.md")

    rutas: list[Path] = []
    if proyecto and root_dir:
        rutas.append(root_dir / "proyectos" / proyecto / ".agentes" / "prompts" / archivo)
    if root_dir:
        rutas.append(root_dir / "herramientas" / "prompts" / archivo)

    for ruta in rutas:
        if ruta.exists():
            return ruta.read_text(encoding="utf-8")

    # Fallback mínimo si no hay prompts en disco.
    return (
        "You are an elite novelist and ruthless production engine for MORGENSTERN. "
        "Output strictly in Spanish Markdown. No filler. No conclusions. No meta-commentary."
    )
