"""MORGENSTERN — Cliente base compatible con la SDK de OpenAI."""

from __future__ import annotations

import os
from typing import Any

from herramientas.providers.base import (
    LLMClient,
    RespuestaLLM,
    _es_error_transitorio_openai,
    _extraer_pensamiento_texto,
    _extraer_tokens_razonamiento,
    _retry_policy_unificado,
    logger,
)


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
        sdk_retries: int | None = None,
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
        if sdk_retries is not None:
            client_kwargs["max_retries"] = sdk_retries
        if extra_headers:
            client_kwargs["default_headers"] = extra_headers
        self._client = AsyncOpenAI(**client_kwargs)

    def _retry_policy(self) -> Any:
        """Devuelve la política de reintentos evaluada en tiempo de ejecución."""
        return _retry_policy_unificado(
            max_retries=self.max_retries,
            predicate=_es_error_transitorio_openai,
            backoff_multiplier=self._backoff_multiplier,
            backoff_min=self._backoff_min,
            backoff_max=self._backoff_max,
        )

    async def aclose(self) -> None:
        """Cierra el cliente ``AsyncOpenAI`` subyacente y sus conexiones."""
        await self._client.close()

    def _generation_options(self) -> dict[str, Any]:
        return {"temperature": self.temperature, "max_tokens": self.max_tokens}

    async def _do_generate(self, system_prompt: str, user_prompt: str) -> RespuestaLLM:
        response = await self._client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            **self._generation_options(),
        )
        return self._respuesta_desde_openai(response)

    async def generate(self, system_prompt: str, user_prompt: str) -> RespuestaLLM:
        await self._aplicar_rate_limit(system_prompt, user_prompt)
        async for attempt in self._retry_policy():
            with attempt:
                respuesta = await self._do_generate(system_prompt, user_prompt)
                await self._registrar_coste_async(respuesta)
                return respuesta
        # Nunca se alcanza; tenacity relanza la última excepción.
        raise RuntimeError("El retryer no devolvió resultado.")

    async def _crear_stream(self, system_prompt: str, user_prompt: str) -> Any:
        """Crea el stream pidiendo ``usage`` real vía ``stream_options``.

        ``stream_options={"include_usage": True}` es compatible con las APIs
        OpenAI-compatible actuales (OpenAI, Kimi, DeepSeek...). Si un provider
        legacy rechaza el parámetro, se reintenta sin él y los tokens se
        estiman por bytes como fallback.
        """
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            **self._generation_options(),
            "stream": True,
        }
        try:
            return await self._client.chat.completions.create(
                **payload,
                stream_options={"include_usage": True},
            )
        except Exception as exc:
            if "stream_options" not in str(exc).lower():
                raise
            logger.warning(
                "El proveedor %s rechazó stream_options; reintentando sin include_usage.",
                self.proveedor,
            )
            return await self._client.chat.completions.create(**payload)

    async def generate_stream(
        self,
        system_prompt: str,
        user_prompt: str,
    ) -> Any:
        """Emite tokens de contenido conforme llegan de la API."""
        await self._aplicar_rate_limit(system_prompt, user_prompt)
        async for attempt in self._retry_policy():
            with attempt:
                response = await self._crear_stream(system_prompt, user_prompt)
                break

        tokens_in_estimados = (
            len(system_prompt.encode("utf-8")) + len(user_prompt.encode("utf-8"))
        ) // 4
        from herramientas.services import StreamingBudgetExceededError, StreamingCircuitBreaker

        breaker = StreamingCircuitBreaker(
            proveedor=self.proveedor,
            modelo=self.model,
            tokens_in=tokens_in_estimados,
        )
        texto_acumulado: list[str] = []
        ultimo_chunk: Any = None

        async def _chunk_iter() -> Any:
            nonlocal ultimo_chunk
            async for chunk in response:
                ultimo_chunk = chunk
                choices = getattr(chunk, "choices", None) or []
                if not choices:
                    # Chunk final de usage (choices vacío) u otro chunk sin delta.
                    continue
                delta = choices[0].delta.content
                if delta:
                    yield delta

        try:
            async for delta in breaker.wrap(_chunk_iter()):
                texto_acumulado.append(delta)
                yield delta
        except StreamingBudgetExceededError as exc:
            logger.warning(
                "Circuit breaker cortó streaming: $%.4f supera el %.0f%% del presupuesto",
                exc.coste_stream,
                breaker.budget_pct * 100,
            )
            raise

        texto = "".join(texto_acumulado)
        usage = getattr(ultimo_chunk, "usage", None) if ultimo_chunk else None
        tokens_entrada = getattr(usage, "prompt_tokens", None) if usage else None
        tokens_salida = getattr(usage, "completion_tokens", None) if usage else None
        if tokens_entrada is None:
            tokens_entrada = tokens_in_estimados
        if tokens_salida is None:
            tokens_salida = max(1, len(texto.encode("utf-8")) // 4)

        await self._registrar_coste_async(
            RespuestaLLM(
                texto=texto,
                tokens_entrada=tokens_entrada,
                tokens_salida=tokens_salida,
                modelo=self.model,
                proveedor=self.proveedor,
            )
        )

    async def llamar_llm_nativo(
        self,
        mensajes: list[dict[str, Any]],
        esquema_tools: list[dict[str, Any]] | None = None,
    ) -> RespuestaLLM:
        """Inyecta de forma nativa la especificación de herramientas según el proveedor."""
        await self._aplicar_rate_limit_mensajes(mensajes)
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": mensajes,
            **self._generation_options(),
        }
        if esquema_tools and self.proveedor in {"openai", "kimi"}:
            payload["tools"] = esquema_tools
            payload["tool_choice"] = "auto"

        async for attempt in self._retry_policy():
            with attempt:
                response = await self._client.chat.completions.create(**payload)
                respuesta = self._respuesta_desde_openai(response)
                await self._registrar_coste_async(respuesta)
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
        tokens_salida = uso.completion_tokens if uso else 0
        return RespuestaLLM(
            texto=texto,
            tokens_entrada=uso.prompt_tokens if uso else 0,
            tokens_salida=tokens_salida,
            modelo=self.model,
            proveedor=self.proveedor,
            tool_calls=tool_calls,
            pensamiento=pensamiento,
            tokens_razonamiento=_extraer_tokens_razonamiento(uso, pensamiento),
        )
