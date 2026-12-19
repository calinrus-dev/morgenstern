"""Cliente oficial de OpenAI y compatibilidad con endpoints Chat Completions."""

from __future__ import annotations

import os
import re
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from openai.types.responses import FunctionToolParam

from herramientas.config import EDITORIAL_MODEL, OPENAI_ENDPOINT
from herramientas.providers.base import RespuestaLLM
from herramientas.providers.openai_compat import _OpenAICompatibleClient


class OpenAIClient(_OpenAICompatibleClient):
    """Cliente de texto y herramientas para OpenAI."""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = "gpt-4o",
        temperature: float = 0.72,
        max_tokens: int = 8192,
        timeout: float = 300.0,
        max_retries: int | None = None,
        *,
        web_editorial: bool = False,
        review_schema: dict[str, Any] | None = None,
    ):
        from openai import APIConnectionError, APIError, RateLimitError

        api_key = api_key or os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise ValueError("Falta OPENAI_API_KEY en el entorno.")

        endpoint = base_url or os.getenv("OPENAI_BASE_URL") or OPENAI_ENDPOINT
        modelo = model or os.getenv("LLM_MODEL") or "gpt-4o"
        super().__init__(
            api_key=api_key,
            base_url=OPENAI_ENDPOINT if web_editorial or review_schema else endpoint,
            model=EDITORIAL_MODEL if web_editorial or review_schema else modelo,
            temperature=temperature
            if web_editorial
            else float(os.getenv("LLM_TEMPERATURE", temperature)),
            max_tokens=1800
            if review_schema
            else (1024 if web_editorial else int(os.getenv("LLM_MAX_TOKENS", max_tokens))),
            timeout=60.0
            if web_editorial or review_schema
            else float(os.getenv("LLM_TIMEOUT_SECONDS", timeout)),
            max_retries=(
                1
                if web_editorial or review_schema
                else max_retries or int(os.getenv("LLM_MAX_RETRIES", "3"))
            ),
            sdk_retries=0 if web_editorial or review_schema else None,
            rate_limit_error_cls=RateLimitError,
            api_error_cls=APIError,
            api_connection_error_cls=APIConnectionError,
            proveedor="openai",
        )
        self._official = (self.base_url or "").rstrip("/") == OPENAI_ENDPOINT
        self._responses = self._official and self.model.startswith("gpt-6")
        self._review_schema = review_schema

    def _generation_options(self) -> dict[str, Any]:
        if not self._official:
            return super()._generation_options()
        options: dict[str, Any] = {"max_completion_tokens": self.max_tokens}
        if not re.match(r"^(?:gpt-[56]|o[1-9])", self.model):
            options["temperature"] = self.temperature
        return options

    def _respuesta_desde_openai(self, response: Any) -> RespuestaLLM:
        result = super()._respuesta_desde_openai(response)
        if self._official:
            # El uso de OpenAI ya incluye el razonamiento en completion_tokens.
            result.tokens_salida = max(0, result.tokens_salida - result.tokens_razonamiento)
        return result

    async def _do_generate(self, system_prompt: str, user_prompt: str) -> RespuestaLLM:
        if not self._responses:
            return await super()._do_generate(system_prompt, user_prompt)
        if self._review_schema:
            structured = await self._client.responses.create(
                model=self.model,
                instructions=system_prompt,
                input=user_prompt,
                max_output_tokens=self.max_tokens,
                reasoning={"effort": "low"},
                text={
                    "format": {
                        "type": "json_schema",
                        "name": "chapter_review",
                        "schema": self._review_schema,
                        "strict": True,
                    }
                },
                store=False,
            )
            result = self._from_response(structured)
            if structured.status != "completed":
                result.texto = ""
            return result
        response = await self._client.responses.create(
            model=self.model,
            instructions=system_prompt,
            input=user_prompt,
            max_output_tokens=self.max_tokens,
            store=False,
        )
        return self._from_response(response)

    def _from_response(self, response: Any) -> RespuestaLLM:
        usage = response.usage
        details = getattr(usage, "output_tokens_details", None)
        reasoning = (getattr(details, "reasoning_tokens", 0) or 0) if usage else 0
        calls = [
            {"id": item.call_id, "function": {"name": item.name, "arguments": item.arguments}}
            for item in response.output
            if item.type == "function_call"
        ]
        return RespuestaLLM(
            texto=response.output_text,
            tokens_entrada=usage.input_tokens if usage else 0,
            tokens_salida=usage.output_tokens - reasoning if usage else 0,
            tokens_razonamiento=reasoning,
            modelo=self.model,
            proveedor=self.proveedor,
            tool_calls=calls,
        )

    async def llamar_llm_nativo(
        self,
        mensajes: list[dict[str, Any]],
        esquema_tools: list[dict[str, Any]] | None = None,
    ) -> RespuestaLLM:
        if not self._responses:
            return await super().llamar_llm_nativo(mensajes, esquema_tools)
        await self._aplicar_rate_limit_mensajes(mensajes)
        items: list[Any] = []
        for mensaje in mensajes:
            if mensaje["role"] == "tool":
                items.append(
                    {
                        "type": "function_call_output",
                        "call_id": mensaje["tool_call_id"],
                        "output": mensaje["content"],
                    }
                )
                continue
            if mensaje.get("content"):
                items.append({"role": mensaje["role"], "content": mensaje["content"]})
            for call in mensaje.get("tool_calls") or []:
                items.append({"type": "function_call", "call_id": call["id"], **call["function"]})
        tools: list[FunctionToolParam] = []
        for tool in esquema_tools or []:
            function = tool["function"]
            tools.append(
                {
                    "type": "function",
                    "name": function["name"],
                    "description": function.get("description", ""),
                    "parameters": function.get("parameters", {"type": "object", "properties": {}}),
                    "strict": function.get("strict", False),
                }
            )
        async for attempt in self._retry_policy():
            with attempt:
                response = await self._client.responses.create(
                    model=self.model,
                    input=items,
                    tools=tools,
                    store=False,
                    max_output_tokens=self.max_tokens,
                )
                result = self._from_response(response)
                await self._registrar_coste_async(result)
                return result
        raise RuntimeError("El proveedor no devolvió una respuesta.")
