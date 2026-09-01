"""Tests para el recolector de telemetría."""

from __future__ import annotations

import json

import pytest

from herramientas.services import (
    JsonFormatter,
    TelemetryCollector,
    configurar_logging_json,
)


@pytest.fixture
def collector(tmp_path, monkeypatch):
    monkeypatch.setenv("MORGENSTERN_TELEMETRY_DISABLED", "false")
    monkeypatch.setenv("MORGENSTERN_TELEMETRY_FILE", str(tmp_path / "telemetry.jsonl"))
    # Forzar reset del singleton para cada test.
    TelemetryCollector._instance = None
    coll = TelemetryCollector()
    coll._reset()
    return coll


def test_record_llm_call_updates_counters(collector):
    collector.record_llm_call(tokens_in=100, tokens_out=50, cost_usd=0.01)
    resumen = collector.summary()
    assert resumen["llm_calls"] == 1
    assert resumen["tokens_in"] == 100
    assert resumen["tokens_out"] == 50
    assert resumen["cost_usd"] == pytest.approx(0.01)


def test_record_task_status(collector):
    collector.record_task("completed")
    collector.record_task("failed")
    collector.record_task("completed")
    resumen = collector.summary()
    assert resumen["tasks_completed"] == 2
    assert resumen["tasks_failed"] == 1


def test_record_artifact_and_pipeline(collector):
    collector.record_artifact_applied()
    collector.record_pipeline(12.5)
    resumen = collector.summary()
    assert resumen["artifacts_applied"] == 1
    assert resumen["pipeline_seconds"] == pytest.approx(12.5)


def test_flush_writes_jsonl(collector, tmp_path):
    collector.record_llm_call(tokens_in=10, tokens_out=5)
    log = collector.flush()
    assert log.exists()
    lineas = log.read_text(encoding="utf-8").strip().splitlines()
    # Un evento por llamada + un snapshot agregado.
    snapshots = [json.loads(linea) for linea in lineas if '"llm_calls"' in linea]
    assert len(snapshots) == 1
    assert snapshots[0]["llm_calls"] == 1
    assert snapshots[0]["tokens_in"] == 10


def test_disabled_collector_ignores_updates(collector, monkeypatch):
    monkeypatch.setenv("MORGENSTERN_TELEMETRY_DISABLED", "true")
    collector._reset()
    collector.record_llm_call(tokens_in=999)
    resumen = collector.summary()
    assert resumen["llm_calls"] == 0


def test_json_formatter():
    import logging

    formatter = JsonFormatter()
    record = logging.LogRecord(
        name="test", level=20, pathname="", lineno=0, msg="hola", args=(), exc_info=None
    )
    salida = formatter.format(record)
    data = json.loads(salida)
    assert data["message"] == "hola"
    assert data["level"] == "INFO"


def test_configurar_logging_json(tmp_path, monkeypatch):
    import logging

    monkeypatch.setenv("MORGENSTERN_LOG_FORMAT", "json")
    log_file = tmp_path / "app.jsonl"
    configurar_logging_json(log_file=log_file, level="INFO")
    logging.info("test json")
    lineas = log_file.read_text(encoding="utf-8").strip().splitlines()
    assert lineas
    data = json.loads(lineas[-1])
    assert data["message"] == "test json"
