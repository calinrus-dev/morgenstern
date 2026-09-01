"""MORGENSTERN — Cliente para modelos locales vía Ollama API."""

from __future__ import annotations

import json
import os
from typing import Any

import httpx

from herramientas.providers.base import (
    LLMClient,
    RespuestaLLM,
    _es_error_transitorio_httpx,
    _retry_policy_unificado,
)


class OllamaClient(LLMClient):
    """Cliente para modelos locales vía Ollama API."""

    proveedor = "ollama"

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

    def _retry_policy(self) -> Any:
        return _retry_policy_unificado(
            max_retries=self.max_retries,
            predicate=_es_error_transitorio_httpx,
        )

    async def aclose(self) -> None:
        """Cierra el cliente httpx subyacente y sus conexiones."""
        await self._client.aclose()

    async def generate(self, system_prompt: str, user_prompt: str) -> RespuestaLLM:
        await self._aplicar_rate_limit(system_prompt, user_prompt)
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
                await self._registrar_coste_async(llm_respuesta)
                return llm_respuesta
        raise RuntimeError("El retryer de Ollama no devolvió resultado.")

    async def llamar_llm_nativo(
        self,
        mensajes: list[dict[str, Any]],
        esquema_tools: list[dict[str, Any]] | None = None,
    ) -> RespuestaLLM:
        """Ollama no soporta nativamente nuestro esquema de tools; emulamos."""
        await self._aplicar_rate_limit_mensajes(mensajes)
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
