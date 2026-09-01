"""Tests para ReasoningCostTracker."""

from __future__ import annotations

import json

import pytest

from herramientas.services import ReasoningCostTracker


@pytest.fixture
def tracker(tmp_path, monkeypatch):
    log = tmp_path / "telemetry.jsonl"
    monkeypatch.setenv("MORGENSTERN_TELEMETRY_FILE", str(log))
    return ReasoningCostTracker(ventana=3)


def _escribir_log(log, registros):
    log.write_text(
        "\n".join(json.dumps(r) for r in registros),
        encoding="utf-8",
    )


def test_ratio_por_defecto_sin_datos(tracker, tmp_path, monkeypatch):
    monkeypatch.setenv("MORGENSTERN_REASONING_RATIO_DEFAULT", "0.25")
    tracker_sin_log = ReasoningCostTracker(ruta_log=tmp_path / "no_existe.jsonl")
    assert tracker_sin_log.ratio_medio_movil("cualquiera") == pytest.approx(0.25)


def test_media_movil_por_modelo(tracker, tmp_path):
    _escribir_log(
        tracker.ruta_log,
        [
            {"modelo": "m1", "tokens_out": 1000, "tokens_reasoning": 100},
            {"modelo": "m1", "tokens_out": 1000, "tokens_reasoning": 200},
            {"modelo": "m1", "tokens_out": 1000, "tokens_reasoning": 300},
            {"modelo": "m1", "tokens_out": 1000, "tokens_reasoning": 400},
            {"modelo": "m2", "tokens_out": 1000, "tokens_reasoning": 999},
        ],
    )

    # Últimas 3 entradas de m1 -> 0.3, 0.4 y la segunda? No, las 4: ratios 0.1,0.2,0.3,0.4
    # últimas 3 = 0.2, 0.3, 0.4 -> media 0.3
    assert tracker.ratio_medio_movil("m1") == pytest.approx(0.3)
    assert tracker.ratio_medio_movil("m2") == pytest.approx(0.999)


def test_estimar_tokens_razonamiento(tracker, tmp_path):
    _escribir_log(
        tracker.ruta_log,
        [
            {"modelo": "m1", "tokens_out": 1000, "tokens_reasoning": 500},
            {"modelo": "m1", "tokens_out": 1000, "tokens_reasoning": 700},
        ],
    )
    ratio = (0.5 + 0.7) / 2
    assert tracker.tokens_razonamiento_estimados("m1", 2000) == int(2000 * ratio)


def test_estimar_coste_total(tracker, tmp_path):
    _escribir_log(
        tracker.ruta_log,
        [
            {"modelo": "m1", "tokens_out": 1000, "tokens_reasoning": 0},
        ],
    )
    coste = tracker.estimar_coste_total("p", "m1", 1000, 2000, 1.0, 3.0)
    expected = (1000 / 1_000_000) * 1.0 + (2000 / 1_000_000) * 3.0
    assert coste == pytest.approx(expected)
