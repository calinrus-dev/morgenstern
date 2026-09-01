"""Cortafuegos de gasto diario para llamadas a LLM."""

from __future__ import annotations

import json
import logging
import os
import time
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import filelock

from herramientas import paths as paths_mod
from herramientas.services.cost_matrix import MATRIZ_COSTES_LLM

logger = logging.getLogger("morgenstern.budget")


class BudgetExceededError(Exception):
    """Se ha alcanzado el límite de gasto diario configurado."""

    def __init__(self, gastado: float, limite: float) -> None:
        super().__init__(
            f"LLM_DAILY_BUDGET_LIMIT alcanzado: ${gastado:.4f}/${limite:.2f} USD"
        )
        self.gastado = gastado
        self.limite = limite


class BudgetGuard:
    """Controla y persiste el gasto diario en llamadas a LLM."""

    ARCHIVO = "costes_diarios.json"

    def __init__(self, ruta_logs: Path | None = None) -> None:
        self._ruta_logs = ruta_logs or paths_mod.ROOT_DIR / "logs"
        self._ruta = self._ruta_logs / self.ARCHIVO
        self._limite_usd = self._cargar_limite()

    @staticmethod
    def _cargar_limite() -> float | None:
        valor = os.getenv("LLM_DAILY_BUDGET_LIMIT", "").strip()
        if not valor:
            return None
        try:
            return float(valor)
        except ValueError:
            logger.warning("LLM_DAILY_BUDGET_LIMIT no es numérico: %s", valor)
            return None

    def _hoy(self) -> str:
        return date.today().isoformat()

    def _leer_registro(self) -> dict[str, Any]:
        if not self._ruta.exists():
            return {"version": "1.0", "dias": {}}
        data: Any = None
        # En Windows, os.replace durante una lectura concurrente produce
        # PermissionError/JSONDecodeError transitorios: reintenta unas veces.
        for intento in range(4):
            try:
                data = json.loads(self._ruta.read_text(encoding="utf-8"))
                break
            except Exception as exc:
                if intento == 3:
                    logger.warning("No se pudo leer %s: %s", self._ruta, exc)
                    return {"version": "1.0", "dias": {}}
                time.sleep(0.05)
        if not isinstance(data, dict):
            return {"version": "1.0", "dias": {}}
        return data

    def _guardar_registro(self, data: dict[str, Any]) -> None:
        self._ruta_logs.mkdir(parents=True, exist_ok=True)
        tmp = self._ruta.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self._ruta)

    def _adquirir_lock(self) -> filelock.FileLock:
        """Lock de fichero sobre ``costes_diarios.lock`` para escrituras atómicas."""
        timeout = float(os.getenv("MORGENSTERN_LOCK_TIMEOUT_SECONDS", "10"))
        return filelock.FileLock(str(self._ruta.with_suffix(".lock")), timeout=timeout)

    def _coste_llamada(
        self,
        proveedor: str,
        modelo: str,
        tokens_in: int,
        tokens_out: int,
        tokens_reasoning: int = 0,
    ) -> float:
        key = f"{proveedor}/{modelo}"
        tarifas = MATRIZ_COSTES_LLM.get(key, {"in": 0.0, "out": 0.0})
        entrada = (tokens_in / 1_000_000) * tarifas["in"]
        # Los tokens de razonamiento se facturan como salida en la mayoría de proveedores.
        salida = ((tokens_out + tokens_reasoning) / 1_000_000) * tarifas["out"]
        return entrada + salida

    def estado_hoy(self) -> dict[str, Any]:
        """Devuelve el estado de gasto del día actual."""
        data = self._leer_registro()
        hoy = data.get("dias", {}).get(
            self._hoy(), {"tokens_in": 0, "tokens_out": 0, "tokens_reasoning": 0, "coste_usd": 0.0}
        )
        return {
            "limite_usd": self._limite_usd,
            "gastado_usd": float(hoy.get("coste_usd", 0.0)),
            "tokens_in": int(hoy.get("tokens_in", 0)),
            "tokens_out": int(hoy.get("tokens_out", 0)),
            "tokens_reasoning": int(hoy.get("tokens_reasoning", 0)),
            "llamadas": int(hoy.get("llamadas", 0)),
        }

    def verificar_presupuesto(self) -> None:
        """Lanza BudgetExceededError si el día actual ya superó el límite."""
        if self._limite_usd is None:
            return
        estado = self.estado_hoy()
        if estado["gastado_usd"] >= self._limite_usd:
            raise BudgetExceededError(estado["gastado_usd"], self._limite_usd)

    def saldo_estimado_suficiente(self, coste_estimado_usd: float) -> bool:
        """Indica si queda margen suficiente para una llamada estimada."""
        if self._limite_usd is None:
            return True
        estado = self.estado_hoy()
        gastado = float(estado["gastado_usd"])
        return (gastado + max(0.0, coste_estimado_usd)) < self._limite_usd

    def registrar_llamada(
        self,
        proveedor: str,
        modelo: str,
        tokens_in: int,
        tokens_out: int,
        tokens_reasoning: int = 0,
    ) -> dict[str, Any]:
        """Registra una llamada y devuelve el estado actualizado del día.

        Toda la secuencia leer-modificar-escribir se ejecuta bajo un lock de
        fichero (``costes_diarios.lock``) para evitar carreras entre procesos
        o threads que registren gasto concurrentemente.
        """
        with self._adquirir_lock():
            self.verificar_presupuesto()

            coste = self._coste_llamada(
                proveedor, modelo, tokens_in, tokens_out, tokens_reasoning
            )
            hoy_str = self._hoy()
            data = self._leer_registro()
            dias = data.setdefault("dias", {})
            hoy = dias.setdefault(
                hoy_str,
                {
                    "tokens_in": 0,
                    "tokens_out": 0,
                    "tokens_reasoning": 0,
                    "coste_usd": 0.0,
                    "llamadas": 0,
                    "ultima_actualizacion": datetime.now(UTC).isoformat(),
                },
            )

            hoy["tokens_in"] = int(hoy.get("tokens_in", 0)) + tokens_in
            hoy["tokens_out"] = int(hoy.get("tokens_out", 0)) + tokens_out
            hoy["tokens_reasoning"] = int(hoy.get("tokens_reasoning", 0)) + tokens_reasoning
            hoy["coste_usd"] = float(hoy.get("coste_usd", 0.0)) + coste
            hoy["llamadas"] = int(hoy.get("llamadas", 0)) + 1
            hoy["ultima_actualizacion"] = datetime.now(UTC).isoformat()

            self._guardar_registro(data)
            coste_hoy = float(hoy["coste_usd"])
            # Leer el estado final dentro del lock: fuera, en Windows, el
            # os.replace de otro thread podría colisionar con la lectura.
            estado = self.estado_hoy()

        if self._limite_usd is not None and coste_hoy >= self._limite_usd:
            raise BudgetExceededError(coste_hoy, self._limite_usd)

        return estado
