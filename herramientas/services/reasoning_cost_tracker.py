"""Tracker de costes de razonamiento para modelos que generan reasoning_content.

Lee el log de telemetría y calcula la media móvil del ratio
``tokens_reasoning / tokens_out`` por modelo. Esta media se usa en el
AutopilotWorker para estimar el coste real de una tarea antes de ejecutarla.
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any

from herramientas import config as app_config

logger = logging.getLogger("morgenstern.reasoning_cost_tracker")

DEFAULT_VENTANA = int(os.getenv("MORGENSTERN_REASONING_VENTANA", "10"))


def _ratio_por_defecto() -> float:
    return float(os.getenv("MORGENSTERN_REASONING_RATIO_DEFAULT", "0.0"))


class ReasoningCostTracker:
    """Calcula ratios históricos de razonamiento a partir de telemetría."""

    def __init__(
        self,
        ruta_log: Path | None = None,
        ventana: int = DEFAULT_VENTANA,
    ) -> None:
        self.ruta_log = ruta_log or (
            Path(os.getenv("MORGENSTERN_TELEMETRY_FILE", app_config.LOG_DIR / "telemetry.jsonl"))
        )
        self.ventana = max(1, ventana)

    def _leer_registros(self) -> list[dict[str, Any]]:
        if not self.ruta_log.exists():
            return []
        registros: list[dict[str, Any]] = []
        try:
            with self.ruta_log.open("r", encoding="utf-8") as f:
                for linea in f:
                    linea = linea.strip()
                    if not linea:
                        continue
                    try:
                        registros.append(json.loads(linea))
                    except json.JSONDecodeError:
                        continue
        except Exception as exc:
            logger.warning("No se pudo leer telemetría para reasoning: %s", exc)
        return registros

    def ratio_medio_movil(self, modelo: str) -> float:
        """Devuelve el ratio medio ``tokens_reasoning / tokens_out`` del modelo.

        Consume los eventos ``llm_call`` que :class:`TelemetryCollector` anexa
        al log JSONL por llamada (los snapshots agregados de ``flush()`` no
        llevan ``modelo`` y se ignoran). Si no hay datos suficientes, devuelve
        ``DEFAULT_RATIO``.
        """
        registros = self._leer_registros()
        ratios: list[float] = []
        for reg in registros:
            if reg.get("tipo") not in (None, "llm_call"):
                continue
            if reg.get("modelo") != modelo:
                continue
            tokens_out = int(reg.get("tokens_out", 0))
            tokens_reasoning = int(reg.get("tokens_reasoning", 0))
            if tokens_out <= 0:
                continue
            ratios.append(tokens_reasoning / tokens_out)

        if not ratios:
            return _ratio_por_defecto()

        # Media móvil sobre las últimas ``ventana`` observaciones.
        ratios = ratios[-self.ventana :]
        return sum(ratios) / len(ratios)

    def tokens_razonamiento_estimados(
        self,
        modelo: str,
        tokens_out_estimados: int,
    ) -> int:
        """Estima los tokens de razonamiento para una salida dada."""
        ratio = self.ratio_medio_movil(modelo)
        if ratio <= 0:
            return 0
        return int(tokens_out_estimados * ratio)

    def estimar_coste_total(
        self,
        proveedor: str,
        modelo: str,
        tokens_in: int,
        tokens_out_estimados: int,
        tarifa_in: float,
        tarifa_out: float,
    ) -> float:
        """Estima el coste total incluyendo razonamiento histórico."""
        tokens_reasoning_est = self.tokens_razonamiento_estimados(
            modelo, tokens_out_estimados
        )
        coste_in = (tokens_in / 1_000_000) * tarifa_in
        coste_out = ((tokens_out_estimados + tokens_reasoning_est) / 1_000_000) * tarifa_out
        return coste_in + coste_out
