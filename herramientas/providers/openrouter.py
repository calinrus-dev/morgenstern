"""MORGENSTERN — Cliente para OpenRouter."""

from __future__ import annotations

import os

from herramientas.providers.openai_compat import _OpenAICompatibleClient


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
