"""Tests de auditoría: cableado de telemetría por llamada con ReasoningCostTracker.

Antes de este cambio ``TelemetryCollector.flush()`` solo escribía snapshots
agregados sin ``modelo``, por lo que ``ReasoningCostTracker`` nunca tenía
datos reales. Ahora ``record_llm_call`` anexa un evento ``llm_call`` por
llamada con ``modelo``/``tokens_out``/``tokens_reasoning``.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from herramientas.services import ReasoningCostTracker, TelemetryCollector


@pytest.fixture
def collector(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TelemetryCollector:
    monkeypatch.setenv("MORGENSTERN_TELEMETRY_DISABLED", "false")
    monkeypatch.setenv("MORGENSTERN_TELEMETRY_FILE", str(tmp_path / "telemetry.jsonl"))
    TelemetryCollector._instance = None
    coll = TelemetryCollector()
    coll._reset()
    return coll


def _leer_eventos(log: Path) -> list[dict]:
    return [json.loads(linea) for linea in log.read_text(encoding="utf-8").splitlines()]


def test_record_llm_call_anexa_evento_por_llamada(
    collector: TelemetryCollector, tmp_path: Path
) -> None:
    collector.record_llm_call(
        tokens_in=100,
        tokens_out=1000,
        tokens_reasoning=250,
        cost_usd=0.001,
        modelo="kimi-k2.5",
    )
    eventos = _leer_eventos(tmp_path / "telemetry.jsonl")
    assert len(eventos) == 1
    evento = eventos[0]
    assert evento["tipo"] == "llm_call"
    assert evento["modelo"] == "kimi-k2.5"
    assert evento["tokens_out"] == 1000
    assert evento["tokens_reasoning"] == 250
    assert evento["timestamp"]


def test_tracker_lee_ratio_real_desde_collector(
    collector: TelemetryCollector, tmp_path: Path
) -> None:
    collector.record_llm_call(tokens_out=1000, tokens_reasoning=200, modelo="m1")
    collector.record_llm_call(tokens_out=1000, tokens_reasoning=400, modelo="m1")
    collector.record_llm_call(tokens_out=1000, tokens_reasoning=900, modelo="m2")
    # El snapshot agregado de flush() no debe contaminar el ratio por modelo.
    collector.flush()

    tracker = ReasoningCostTracker(ruta_log=tmp_path / "telemetry.jsonl")
    assert tracker.ratio_medio_movil("m1") == pytest.approx(0.3)
    assert tracker.ratio_medio_movil("m2") == pytest.approx(0.9)
    assert tracker.tokens_razonamiento_estimados("m1", 4000) == 1200


def test_eventos_sin_modelo_no_rompen_tracker(
    collector: TelemetryCollector, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Llamadas sin ``modelo`` (p. ej. application_service) se ignoran."""
    monkeypatch.setenv("MORGENSTERN_REASONING_RATIO_DEFAULT", "0.0")
    collector.record_llm_call(tokens_out=1000, tokens_reasoning=500)
    tracker = ReasoningCostTracker(ruta_log=tmp_path / "telemetry.jsonl")
    assert tracker.ratio_medio_movil("m1") == pytest.approx(0.0)
