"""Tests para cost_matrix."""

from __future__ import annotations

import pytest

from herramientas.services import (
    MATRIZ_COSTES_LLM,
    calcular_coste_exacto,
    listar_modelos_con_costes,
)


@pytest.mark.parametrize(
    ("key", "tokens_in", "tokens_out", "esperado"),
    [
        ("openai/gpt-4o", 1_000_000, 1_000_000, 12.50),
        ("kimi/kimi-k1-256k", 2_000_000, 500_000, 2.00),
        ("deepseek/deepseek-chat", 1_000_000, 1_000_000, 1.37),
    ],
)
def test_calcular_coste_exacto(key, tokens_in, tokens_out, esperado):
    proveedor, modelo = key.split("/", 1)
    coste = calcular_coste_exacto(proveedor, modelo, tokens_in, tokens_out)
    assert coste == pytest.approx(esperado, abs=0.01)


def test_calcular_coste_exacto_proveedor_desconocido():
    coste = calcular_coste_exacto("desconocido", "modelo", 1_000_000, 1_000_000)
    assert coste == 0.0


def test_matriz_incluye_proveedores_soportados():
    for key in (
        "openai/gpt-4o",
        "anthropic/claude-3-5-sonnet",
        "gemini/gemini-1.5-flash",
        "kimi/kimi-k1-256k",
        "openrouter/anthropic/claude-3.5-sonnet",
        "deepseek/deepseek-chat",
    ):
        assert key in MATRIZ_COSTES_LLM, f"Falta tarifa para {key}"


def test_listar_modelos_con_costes():
    modelos = listar_modelos_con_costes()
    assert modelos == MATRIZ_COSTES_LLM
