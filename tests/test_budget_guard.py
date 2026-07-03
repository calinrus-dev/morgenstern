"""Tests para el cortafuegos de gasto diario de LLM."""

from __future__ import annotations

import pytest

from herramientas.services.budget_guard import BudgetExceededError, BudgetGuard


@pytest.fixture
def guard_sin_limite(tmp_path):
    return BudgetGuard(ruta_logs=tmp_path)


def test_estado_hoy_inicial(guard_sin_limite: BudgetGuard) -> None:
    estado = guard_sin_limite.estado_hoy()
    assert estado["gastado_usd"] == 0.0
    assert estado["tokens_in"] == 0
    assert estado["tokens_out"] == 0
    assert estado["llamadas"] == 0
    assert estado["limite_usd"] is None


def test_registrar_llamada_acumula(guard_sin_limite: BudgetGuard) -> None:
    estado = guard_sin_limite.registrar_llamada("openai", "gpt-4o", 1_000_000, 500_000)
    assert estado["tokens_in"] == 1_000_000
    assert estado["tokens_out"] == 500_000
    assert estado["llamadas"] == 1
    assert estado["gastado_usd"] > 0.0

    estado2 = guard_sin_limite.registrar_llamada("openai", "gpt-4o", 0, 0)
    assert estado2["llamadas"] == 2
    assert estado2["gastado_usd"] == estado["gastado_usd"]


def test_verificar_presupuesto_sin_limite_no_falla(guard_sin_limite: BudgetGuard) -> None:
    guard_sin_limite.registrar_llamada("openai", "gpt-4o", 10_000_000, 10_000_000)
    guard_sin_limite.verificar_presupuesto()


def test_limite_alcanzado_lanza_excepcion(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("LLM_DAILY_BUDGET_LIMIT", "0.5")
    guard = BudgetGuard(ruta_logs=tmp_path)
    with pytest.raises(BudgetExceededError):
        guard.registrar_llamada("openai", "gpt-4o", 1_000_000, 1_000_000)


def test_verificar_presupuesto_lanza_si_ya_superado(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("LLM_DAILY_BUDGET_LIMIT", "0.1")
    guard = BudgetGuard(ruta_logs=tmp_path)
    with pytest.raises(BudgetExceededError):
        guard.registrar_llamada("openai", "gpt-4o", 1_000_000, 0)

    with pytest.raises(BudgetExceededError):
        guard.verificar_presupuesto()


def test_limite_invalido_se_ignora(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("LLM_DAILY_BUDGET_LIMIT", "no-es-numero")
    guard = BudgetGuard(ruta_logs=tmp_path)
    assert guard._limite_usd is None
    guard.registrar_llamada("openai", "gpt-4o", 1_000_000, 1_000_000)
    assert guard.estado_hoy()["limite_usd"] is None


def test_modelo_desconocido_coste_cero(guard_sin_limite: BudgetGuard) -> None:
    estado = guard_sin_limite.registrar_llamada("desconocido", "modelo-x", 1_000_000, 1_000_000)
    assert estado["gastado_usd"] == 0.0
