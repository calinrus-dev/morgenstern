"""
Matriz de costes de modelos LLM para MORGENSTERN.

Centraliza las tarifas por millón de tokens y el cálculo de coste exacto
para evitar dependencias circulares entre el presupuesto y el dashboard.
"""

from __future__ import annotations

# Tarifas aproximadas por millón de tokens; verificar en la web oficial antes de producción.
MATRIZ_COSTES_LLM: dict[str, dict[str, float]] = {
    "openai/gpt-6.1-terra": {"in": 1.0, "out": 5.0},
    "openai/gpt-5.4-mini": {"in": 0.75, "out": 4.50},
    "openai/gpt-4.1-mini": {"in": 0.40, "out": 1.60},
    "openai/gpt-4o": {"in": 2.50, "out": 10.00},
    "openai/gpt-4o-mini": {"in": 0.15, "out": 0.60},
    "openai/gpt-4-turbo": {"in": 10.00, "out": 30.00},
    "anthropic/claude-3-5-sonnet": {"in": 3.00, "out": 15.00},
    "anthropic/claude-3-opus": {"in": 15.00, "out": 75.00},
    "anthropic/claude-3-haiku": {"in": 0.25, "out": 1.25},
    "gemini/gemini-1.5-flash": {"in": 0.35, "out": 1.05},
    "gemini/gemini-1.5-pro": {"in": 3.50, "out": 10.50},
    "kimi/kimi-k2.5": {"in": 2.00, "out": 10.00},
    "kimi/kimi-k2": {"in": 2.00, "out": 10.00},
    "kimi/kimi-k1-256k": {"in": 0.50, "out": 2.00},
    "openrouter/anthropic/claude-3.5-sonnet": {"in": 3.00, "out": 15.00},
    "openrouter/openai/gpt-4o": {"in": 2.50, "out": 10.00},
    "deepseek/deepseek-chat": {"in": 0.27, "out": 1.10},
    "deepseek/deepseek-reasoner": {"in": 0.55, "out": 2.19},
    "grok/grok-2": {"in": 2.00, "out": 10.00},
    "grok/grok-3": {"in": 3.00, "out": 15.00},
    "mock/mock": {"in": 0.00, "out": 0.00},
}


def calcular_coste_exacto(proveedor: str, modelo: str, tokens_in: int, tokens_out: int) -> float:
    """Calcula el gasto financiero exacto de una llamada para el bloqueo por presupuesto."""
    key = f"{proveedor}/{modelo}"
    tarifas = MATRIZ_COSTES_LLM.get(key, {"in": 0.0, "out": 0.0})

    coste_entrada = (tokens_in / 1_000_000) * tarifas["in"]
    coste_salida = (tokens_out / 1_000_000) * tarifas["out"]

    return coste_entrada + coste_salida


def calcular_coste_con_razonamiento(
    proveedor: str,
    modelo: str,
    tokens_in: int,
    tokens_out: int,
    tokens_reasoning: int = 0,
) -> float:
    """Calcula el coste teniendo en cuenta tokens de razonamiento facturados como salida."""
    return calcular_coste_exacto(proveedor, modelo, tokens_in, tokens_out + tokens_reasoning)


def listar_modelos_con_costes() -> dict[str, dict[str, float]]:
    """Devuelve la matriz completa de costes por modelo."""
    return dict(MATRIZ_COSTES_LLM)
