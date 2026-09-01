"""MORGENSTERN — Cliente para Kimi / Moonshot AI."""

from __future__ import annotations

import os

from herramientas.providers.openai_compat import _OpenAICompatibleClient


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

        # Los modelos razonadores de Kimi (kimi-k1.x y kimi-k2.x) exigen temperature=1.
        temp_final = float(os.getenv("LLM_TEMPERATURE", temperature))
        if modelo_resuelto.startswith(("kimi-k1", "kimi-k2")):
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
