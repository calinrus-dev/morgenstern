"""MORGENSTERN — Paquete de proveedores de LLM.

Factoría unificada y re-exportaciones para mantener la API pública estable.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Callable
from pathlib import Path

from herramientas import config as app_config
from herramientas.providers.anthropic import AnthropicClient
from herramientas.providers.base import (
    LLMClient,
    RespuestaLLM,
    _es_error_transitorio_anthropic,
    _es_error_transitorio_httpx,
    _es_error_transitorio_openai,
    _extraer_pensamiento_texto,
    _extraer_tokens_razonamiento,
    _local_fallback_habilitado,
    _retry_policy_unificado,
)
from herramientas.providers.composite import CompositeLLMClient
from herramientas.providers.deepseek import DeepSeekClient
from herramientas.providers.gemini import GeminiClient
from herramientas.providers.grok import GrokClient
from herramientas.providers.kimi import KimiClient
from herramientas.providers.mock import MockLLMClient
from herramientas.providers.ollama import OllamaClient
from herramientas.providers.openai import OpenAIClient
from herramientas.providers.openai_compat import _OpenAICompatibleClient
from herramientas.providers.openrouter import OpenRouterClient
from herramientas.providers.vllm import VllmClient

logger = logging.getLogger("morgenstern.providers")

__all__ = [
    "AnthropicClient",
    "CompositeLLMClient",
    "DeepSeekClient",
    "GeminiClient",
    "GrokClient",
    "KimiClient",
    "LLMClient",
    "MockLLMClient",
    "OllamaClient",
    "OpenAIClient",
    "OpenRouterClient",
    "RespuestaLLM",
    "VllmClient",
    "_OpenAICompatibleClient",
    "_es_error_transitorio_anthropic",
    "_es_error_transitorio_httpx",
    "_es_error_transitorio_openai",
    "_extraer_pensamiento_texto",
    "_extraer_tokens_razonamiento",
    "_local_fallback_habilitado",
    "_retry_policy_unificado",
    "cargar_system_prompt",
    "crear_cliente_llm",
]


def crear_cliente_llm(proveedor: str | None = None, modelo: str | None = None) -> LLMClient:
    """Crea un cliente LLM a partir del proveedor configurado."""
    proveedor = (proveedor or os.getenv("LLM_PROVIDER") or "kimi").lower()
    fallback = (os.getenv("LLM_FALLBACK_PROVIDER") or "").lower()

    builders: dict[str, Callable[[], LLMClient]] = {
        "kimi": lambda: KimiClient(model=modelo),
        "openai": lambda: OpenAIClient(model=modelo),
        "openrouter": lambda: OpenRouterClient(model=modelo),
        "deepseek": lambda: DeepSeekClient(model=modelo),
        "grok": lambda: GrokClient(model=modelo),
        "anthropic": lambda: AnthropicClient(model=modelo),
        "gemini": lambda: GeminiClient(model=modelo),
        "ollama": lambda: OllamaClient(model=modelo),
        "vllm": lambda: VllmClient(model=modelo),
        "mock": MockLLMClient,
    }

    def _build(nombre: str) -> LLMClient:
        builder = builders.get(nombre)
        if builder is None:
            raise ValueError(f"Proveedor de LLM no soportado: {nombre}")
        return builder()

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
        "escritura": "redactor",
        "redactor": "redactor",
        "reescritura": "redactor",
        "auditoria": "auditor_narrativo",
        "auditor_narrativo": "auditor_narrativo",
        "auditor_formato": "auditor_formato",
    }
    base = mapping.get(modo, "redactor")

    esquema = None
    if proyecto and root_dir:
        from herramientas.services import cargar_esquema_proyecto, prompt_key_para_esquema

        esquema = cargar_esquema_proyecto(proyecto, root_dir=root_dir)

    archivos: list[str] = []
    if esquema:
        archivos.append(f"{prompt_key_para_esquema(base, esquema)}.md")
    archivos.append(f"{base}.md")

    rutas: list[Path] = []
    if proyecto and root_dir:
        for archivo in archivos:
            rutas.append(root_dir / "proyectos" / proyecto / ".agentes" / "prompts" / archivo)
    global_root = root_dir or app_config.ROOT_DIR
    for archivo in archivos:
        rutas.append(global_root / "herramientas" / "prompts" / archivo)
    # El workspace puede vivir fuera del código instalado (Tauri/CLI/wheel).
    packaged = Path(__file__).resolve().parents[1] / "prompts"
    for archivo in archivos:
        rutas.append(packaged / archivo)

    for ruta in rutas:
        if ruta.exists():
            return ruta.read_text(encoding="utf-8")

    # Fallback mínimo si no hay prompts en disco.
    return (
        "You are an elite novelist and ruthless production engine for MORGENSTERN. "
        "Output strictly in Spanish Markdown. No filler. No conclusions. No meta-commentary."
    )
