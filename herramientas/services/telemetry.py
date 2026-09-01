"""Telemetría mínima de MORGENSTERN.

Recopila contadores de uso (LLM, tareas, artefactos, pipelines) y los exporta a
un archivo JSONL. También permite activar logs en formato JSON mediante
``MORGENSTERN_LOG_FORMAT=json``.
"""

from __future__ import annotations

import json
import logging
import os
import threading
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from herramientas import config as app_config

logger = logging.getLogger("morgenstern.telemetry")


@dataclass
class TelemetrySnapshot:
    """Instantánea de métricas de producción."""

    llm_calls: int = 0
    tokens_in: int = 0
    tokens_out: int = 0
    tokens_reasoning: int = 0
    cost_usd: float = 0.0
    tasks_completed: int = 0
    tasks_failed: int = 0
    artifacts_applied: int = 0
    pipeline_seconds: float = 0.0
    timestamp: str = field(default_factory=lambda: datetime.now(UTC).isoformat())


class TelemetryCollector:
    """Recolector singleton de métricas de producción."""

    _instance: TelemetryCollector | None = None
    _inst_lock = threading.Lock()

    def __new__(cls) -> TelemetryCollector:
        if cls._instance is None:
            with cls._inst_lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._reset()
        return cls._instance

    def _reset(self) -> None:
        self._snap = TelemetrySnapshot()
        self._data_lock = threading.Lock()
        self._log_file = Path(
            os.getenv("MORGENSTERN_TELEMETRY_FILE", app_config.LOG_DIR / "telemetry.jsonl")
        )
        self._enabled = os.getenv("MORGENSTERN_TELEMETRY_DISABLED", "").lower() != "true"

    @property
    def enabled(self) -> bool:
        return self._enabled

    def record_llm_call(
        self,
        tokens_in: int = 0,
        tokens_out: int = 0,
        cost_usd: float = 0.0,
        tokens_reasoning: int = 0,
        modelo: str | None = None,
    ) -> None:
        """Registra una llamada al LLM.

        Además de actualizar los contadores agregados, anexa al log JSONL un
        evento ``llm_call`` por llamada con ``modelo``, ``tokens_out`` y
        ``tokens_reasoning`` para que :class:`ReasoningCostTracker` disponga
        de datos reales por modelo.
        """
        if not self._enabled:
            return
        with self._data_lock:
            self._snap.llm_calls += 1
            self._snap.tokens_in += tokens_in
            self._snap.tokens_out += tokens_out
            self._snap.tokens_reasoning += tokens_reasoning
            self._snap.cost_usd += cost_usd
        self._anexar_evento_llm(
            modelo=modelo,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            tokens_reasoning=tokens_reasoning,
            cost_usd=cost_usd,
        )

    def _anexar_evento_llm(
        self,
        *,
        modelo: str | None,
        tokens_in: int,
        tokens_out: int,
        tokens_reasoning: int,
        cost_usd: float,
    ) -> None:
        """Anexa un evento por llamada al log JSONL (best-effort)."""
        evento = {
            "tipo": "llm_call",
            "timestamp": datetime.now(UTC).isoformat(),
            "modelo": modelo,
            "tokens_in": tokens_in,
            "tokens_out": tokens_out,
            "tokens_reasoning": tokens_reasoning,
            "cost_usd": cost_usd,
        }
        try:
            self._log_file.parent.mkdir(parents=True, exist_ok=True)
            with self._log_file.open("a", encoding="utf-8") as f:
                f.write(json.dumps(evento, ensure_ascii=False) + "\n")
        except OSError as exc:
            logger.warning("No se pudo anexar evento de telemetría LLM: %s", exc)

    def record_task(self, status: str) -> None:
        """Registra el resultado de una tarea."""
        if not self._enabled:
            return
        with self._data_lock:
            if status == "completed":
                self._snap.tasks_completed += 1
            elif status == "failed":
                self._snap.tasks_failed += 1

    def record_artifact_applied(self) -> None:
        """Registra la aplicación de un artefacto."""
        if not self._enabled:
            return
        with self._data_lock:
            self._snap.artifacts_applied += 1

    def record_pipeline(self, duration: float) -> None:
        """Registra la duración de un pipeline de exportación."""
        if not self._enabled:
            return
        with self._data_lock:
            self._snap.pipeline_seconds += duration

    def snapshot(self) -> TelemetrySnapshot:
        """Devuelve una copia inmutable de las métricas actuales."""
        with self._data_lock:
            return TelemetrySnapshot(**asdict(self._snap))

    def summary(self) -> dict[str, Any]:
        """Devuelve el resumen como dict."""
        return asdict(self.snapshot())

    def flush(self) -> Path:
        """Escribe la instantánea actual en el log JSONL."""
        snap = self.snapshot()
        self._log_file.parent.mkdir(parents=True, exist_ok=True)
        linea = json.dumps(asdict(snap), ensure_ascii=False)
        with self._log_file.open("a", encoding="utf-8") as f:
            f.write(linea + "\n")
        return self._log_file


class JsonFormatter(logging.Formatter):
    """Formatter que emite cada log como una línea JSON."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


def configurar_logging_json(
    level: str | None = None,
    log_file: Path | str | None = None,
) -> None:
    """Configura logging con salida JSON (archivo + stderr)."""
    from herramientas.config import LOG_DIR, LOG_LEVEL

    LOG_DIR.mkdir(parents=True, exist_ok=True)
    effective_level = (level or LOG_LEVEL).upper()
    effective_file = Path(log_file or app_config.LOG_FILE)

    formatter = JsonFormatter()
    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)
    file_handler = logging.FileHandler(effective_file, encoding="utf-8")
    file_handler.setFormatter(formatter)

    logging.basicConfig(
        level=effective_level,
        handlers=[stream_handler, file_handler],
        force=True,
    )


def get_collector() -> TelemetryCollector:
    """Devuelve el recolector de telemetría global."""
    return TelemetryCollector()
