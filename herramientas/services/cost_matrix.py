"""
Matriz de costes de modelos LLM para MORGENSTERN.

Centraliza las tarifas por millón de tokens y el cálculo de coste exacto
para evitar dependencias circulares entre el presupuesto y el dashboard.
"""

from __future__ import annotations

MATRIZ_COSTES_LLM = {
    # Tarifas aproximadas por millón de tokens; verificar en la web oficial antes de producción.
    "openai/gpt-4o": {"in": 2.50, "out": 10.00},
    "anthropic/claude-3-5-sonnet": {"in": 3.00, "out": 15.00},
    "gemini/gemini-1.5-flash": {"in": 0.35, "out": 1.05},
    "kimi/kimi-k2.5": {"in": 2.00, "out": 10.00},
    "kimi/kimi-k1-256k": {"in": 0.50, "out": 2.00},
    "openrouter/anthropic/claude-3.5-sonnet": {"in": 3.00, "out": 15.00},
    "deepseek/deepseek-chat": {"in": 0.27, "out": 1.10},
}


def calcular_coste_exacto(proveedor: str, modelo: str, tokens_in: int, tokens_out: int) -> float:
    """Calcula el gasto financiero exacto de una llamada para el bloqueo por presupuesto."""
    key = f"{proveedor}/{modelo}"
    tarifas = MATRIZ_COSTES_LLM.get(key, {"in": 0.0, "out": 0.0})

    coste_entrada = (tokens_in / 1_000_000) * tarifas["in"]
    coste_salida = (tokens_out / 1_000_000) * tarifas["out"]

    return coste_entrada + coste_salida
