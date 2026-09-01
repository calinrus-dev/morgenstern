"""MORGENSTERN — Cliente nativo para Google Gemini (SDK google-genai)."""

from __future__ import annotations

import json
import os
from typing import Any

from herramientas.providers.base import LLMClient, RespuestaLLM, _retry_policy_unificado


class GeminiClient(LLMClient):
    """Cliente nativo para la API de Google Gemini usando el SDK oficial actual."""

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
        from google import genai
        from google.genai import types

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
        self._types = types
        self._client = genai.Client(api_key=api_key)

    async def generate(self, system_prompt: str, user_prompt: str) -> RespuestaLLM:
        await self._aplicar_rate_limit(system_prompt, user_prompt)
        config = self._types.GenerateContentConfig(
            system_instruction=system_prompt or None,
            temperature=self.temperature,
            max_output_tokens=self.max_tokens,
        )

        async def _call() -> Any:
            return await self._client.aio.models.generate_content(
                model=self.model,
                contents=user_prompt,
                config=config,
            )

        response = await self._with_retry(_call)
        respuesta = self._parse_response(response)
        await self._registrar_coste_async(respuesta)
        return respuesta

    async def llamar_llm_nativo(
        self,
        mensajes: list[dict[str, Any]],
        esquema_tools: list[dict[str, Any]] | None = None,
    ) -> RespuestaLLM:
        """Inyecta herramientas en formato nativo de Gemini."""
        await self._aplicar_rate_limit_mensajes(mensajes)
        system_instruction, contents = self._convertir_mensajes(mensajes)
        tools = self._traducir_a_formato_gemini(esquema_tools)

        config = self._types.GenerateContentConfig(
            system_instruction=system_instruction,
            temperature=self.temperature,
            max_output_tokens=self.max_tokens,
            tools=tools or None,
        )

        async def _call() -> Any:
            return await self._client.aio.models.generate_content(
                model=self.model,
                contents=contents,
                config=config,
            )

        response = await self._with_retry(_call)
        respuesta = self._parse_response(response)
        await self._registrar_coste_async(respuesta)
        return respuesta

    async def _with_retry(self, call: Any) -> Any:
        def _gemini_retryable(exc: BaseException) -> bool:
            return not isinstance(exc, (ValueError, TypeError, KeyError, AttributeError))

        async for attempt in _retry_policy_unificado(
            max_retries=self.max_retries,
            predicate=_gemini_retryable,
        ):
            with attempt:
                return await call()
        raise RuntimeError("Retry policy finalizó sin resultado")  # pragma: no cover

    def _parse_response(self, response: Any) -> RespuestaLLM:
        texto = ""
        tool_calls: list[dict[str, Any]] = []
        candidate = response.candidates[0]
        for part in candidate.content.parts:
            if getattr(part, "text", None):
                texto += part.text
            function_call = getattr(part, "function_call", None)
            if function_call:
                args: dict[str, Any] = {}
                raw_args = getattr(function_call, "args", None)
                if raw_args is not None:
                    try:
                        args = dict(raw_args)
                    except TypeError:
                        args = {}
                tool_calls.append(
                    {
                        "id": "",
                        "function": {
                            "name": getattr(function_call, "name", ""),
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
        return respuesta

    def _convertir_mensajes(
        self, mensajes: list[dict[str, Any]]
    ) -> tuple[str | None, list[Any]]:
        """Separa system instruction y convierte mensajes al formato Gemini."""
        system_parts: list[str] = []
        contents: list[Any] = []

        for mensaje in mensajes:
            role = mensaje.get("role", "user")
            content = mensaje.get("content", "")
            if role == "system":
                system_parts.append(str(content))
            elif role == "tool":
                tool_use_id = mensaje.get("tool_call_id", "")
                contents.append(
                    self._types.Content(
                        role="user",
                        parts=[
                            self._types.Part.from_function_response(
                                name="",
                                response={
                                    "tool_use_id": tool_use_id,
                                    "output": str(content),
                                },
                            )
                        ],
                    )
                )
            elif role == "assistant":
                contents.append(
                    self._types.Content(
                        role="model",
                        parts=[self._types.Part.from_text(text=str(content))],
                    )
                )
            else:
                contents.append(
                    self._types.Content(
                        role="user",
                        parts=[self._types.Part.from_text(text=str(content))],
                    )
                )

        system_instruction = "\n\n".join(system_parts) if system_parts else None
        return system_instruction, contents

    def _traducir_a_formato_gemini(
        self, esquema_tools: list[dict[str, Any]] | None
    ) -> list[Any] | None:
        """Convierte esquemas OpenAI al formato de herramientas de Gemini."""
        if not esquema_tools:
            return None
        declarations: list[Any] = []
        for tool in esquema_tools:
            if tool.get("type") != "function":
                continue
            fn = tool.get("function", {})
            declarations.append(
                self._types.FunctionDeclaration(
                    name=fn.get("name", ""),
                    description=fn.get("description", ""),
                    parameters=fn.get("parameters", {"type": "object"}),
                )
            )
        if not declarations:
            return None
        return [self._types.Tool(function_declarations=declarations)]
