"""MORGENSTERN — Cliente para servidores vLLM compatibles con OpenAI."""

from __future__ import annotations

import os

from herramientas.providers.openai_compat import _OpenAICompatibleClient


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
