"""MORGENSTERN — Cliente nativo para Anthropic (Claude)."""

from __future__ import annotations

import json
import os
from typing import Any

from herramientas.providers.base import (
    LLMClient,
    RespuestaLLM,
    _es_error_transitorio_anthropic,
    _retry_policy_unificado,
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

    def _retry_policy(self) -> Any:
        """Devuelve la política de reintentos evaluada en tiempo de ejecución."""
        return _retry_policy_unificado(
            max_retries=self.max_retries,
            predicate=_es_error_transitorio_anthropic,
            backoff_multiplier=self._backoff_multiplier,
            backoff_min=self._backoff_min,
            backoff_max=self._backoff_max,
        )

    async def aclose(self) -> None:
        """Cierra el cliente ``AsyncAnthropic`` subyacente y sus conexiones."""
        cerrar = getattr(self._client, "close", None)
        if cerrar is not None:
            await cerrar()

    async def generate(self, system_prompt: str, user_prompt: str) -> RespuestaLLM:
        await self._aplicar_rate_limit(system_prompt, user_prompt)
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
        await self._aplicar_rate_limit_mensajes(mensajes)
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
        await self._registrar_coste_async(respuesta)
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
