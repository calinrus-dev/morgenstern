"""MORGENSTERN — Cliente nativo para DeepSeek."""

from __future__ import annotations

import os

from herramientas.providers.openai_compat import _OpenAICompatibleClient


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
