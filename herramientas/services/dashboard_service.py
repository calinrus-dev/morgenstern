"""
Cuadro de mandos de producción de MORGENSTERN.

Ofrece métricas del proyecto (progreso, palabras, capítulos, staging) y
persiste/acumula los costes de uso del LLM en disco.
"""

from __future__ import annotations

import json
import logging
import os
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from herramientas import paths as paths_mod
from herramientas.services.artifact_service import ArtifactService, ultima_version_texto
from herramientas.services.budget_guard import BudgetGuard
from herramientas.services.models import CostSnapshot
from herramientas.services.task_registry import TaskRegistry

logger = logging.getLogger("morgenstern.services.dashboard_service")


class DashboardServiceError(Exception):
    """Error controlado del cuadro de mandos."""




class DashboardService:
    """Calcula métricas de producción y gestiona costes acumulados."""

    def __init__(
        self,
        proyecto: str,
        task_registry: TaskRegistry | None = None,
    ) -> None:
        self.proyecto = proyecto
        self._ruta_proyecto = paths_mod.ruta_proyecto(proyecto)
        self._ruta_costes = self._ruta_proyecto / ".agentes" / "memoria" / "costes.json"
        self.task_registry = task_registry

    def estado_proyecto(self) -> dict[str, Any]:
        """Devuelve un dict con métricas globales del proyecto."""
        arcos_data: list[dict[str, Any]] = []
        total_caps = 0
        caps_con_texto = 0
        palabras_totales = 0

        for ruta_arco in paths_mod.iter_contenedores_raiz(self.proyecto):
            caps = self._analizar_contenedor(ruta_arco)
            arcos_data.append(caps)
            total_caps += caps["total"]
            caps_con_texto += caps["con_texto"]
            palabras_totales += caps["palabras"]

        artefactos = ArtifactService(self.proyecto).listar_artefactos()
        tareas_pendientes = 0
        if self.task_registry:
            tareas_pendientes = len(self.task_registry.pendientes_aprobadas())

        return {
            "proyecto": self.proyecto,
            "arcos": len(arcos_data),
            "capitulos_total": total_caps,
            "capitulos_con_texto": caps_con_texto,
            "capitulos_pendientes": total_caps - caps_con_texto,
            "palabras_totales": palabras_totales,
            "progreso_porcentaje": (
                round((caps_con_texto / total_caps) * 100, 1) if total_caps else 0.0
            ),
            "artefactos_en_staging": len(artefactos),
            "tareas_pendientes_aprobadas": tareas_pendientes,
            "detalle_arcos": arcos_data,
        }

    def _analizar_contenedor(self, ruta_contenedor: Path) -> dict[str, Any]:
        """Analiza un contenedor raíz y devuelve métricas de sus niveles hoja."""
        root_dir = self._ruta_proyecto.parent.parent
        caps = [
            p
            for p in paths_mod.iter_niveles_hoja(self.proyecto, root_dir=root_dir)
            if p.is_relative_to(ruta_contenedor)
        ]
        total = len(caps)
        con_texto = 0
        palabras = 0
        for ruta_cap in caps:
            ultima = ultima_version_texto(ruta_cap)
            if ultima is not None:
                con_texto += 1
                texto = ultima.read_text(encoding="utf-8")
                palabras += len(texto.split())

        return {
            "nombre": ruta_contenedor.name,
            "total": total,
            "con_texto": con_texto,
            "pendientes": total - con_texto,
            "palabras": palabras,
            "progreso": round((con_texto / total) * 100, 1) if total else 0.0,
        }

    def resumen_costes(self) -> CostSnapshot:
        """Carga el snapshot acumulado de costes del proyecto."""
        if not self._ruta_costes.exists():
            return CostSnapshot(
                presupuesto_usd=self._cargar_presupuesto_config(),
            )
        try:
            data = json.loads(self._ruta_costes.read_text(encoding="utf-8"))
            return CostSnapshot(
                tokens_entrada=data.get("tokens_entrada", 0),
                tokens_salida=data.get("tokens_salida", 0),
                tokens_razonamiento=data.get("tokens_razonamiento", 0),
                dinero_quemado_usd=data.get("dinero_quemado_usd", 0.0),
                iteraciones=data.get("iteraciones", 0),
                presupuesto_usd=data.get(
                    "presupuesto_usd",
                    self._cargar_presupuesto_config(),
                ),
            )
        except Exception as exc:
            logger.warning(
                "costes.json corrupto en %s (%s); se reinicia el snapshot vacío.",
                self._ruta_costes,
                exc,
            )
            return CostSnapshot(
                presupuesto_usd=self._cargar_presupuesto_config(),
            )

    def agregar_coste(
        self,
        tokens_in: int,
        tokens_out: int,
        coste_usd: float,
        tokens_reasoning: int = 0,
    ) -> CostSnapshot:
        """Acumula un coste y lo persiste."""
        snapshot = self.resumen_costes()
        snapshot.agregar(tokens_in, tokens_out, coste_usd, tokens_reasoning)
        self._guardar_costes(snapshot)
        return snapshot

    def guardar_costes(self, snapshot: CostSnapshot) -> None:
        """Persiste un snapshot de costes."""
        self._guardar_costes(snapshot)

    def _guardar_costes(self, snapshot: CostSnapshot) -> None:
        self._ruta_costes.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._ruta_costes.with_suffix(".json.tmp")
        tmp.write_text(
            json.dumps(asdict(snapshot), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        tmp.replace(self._ruta_costes)

    def _cargar_presupuesto_config(self) -> float | None:
        """Lee presupuesto desde variable de entorno."""
        valor = os.getenv("LLM_BUDGET_USD")
        if not valor:
            return None
        try:
            return float(valor)
        except ValueError:
            return None

    def registrar_metrica(
        self,
        *,
        proveedor: str,
        modelo: str,
        capitulo: str | None = None,
        tokens_in: int,
        tokens_out: int,
        coste_usd: float,
        duracion_ms: int | None = None,
    ) -> None:
        """Escribe una métrica detallada en logs/metricas.jsonl."""
        ruta_logs = paths_mod.ROOT_DIR / "logs"
        ruta_logs.mkdir(parents=True, exist_ok=True)
        ruta_metricas = ruta_logs / "metricas.jsonl"
        entrada = {
            "timestamp": datetime.now(UTC).isoformat(),
            "proyecto": self.proyecto,
            "proveedor": proveedor,
            "modelo": modelo,
            "capitulo": capitulo,
            "tokens_in": tokens_in,
            "tokens_out": tokens_out,
            "coste_usd": coste_usd,
            "duracion_ms": duracion_ms,
        }
        with ruta_metricas.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entrada, ensure_ascii=False) + "\n")

    def _leer_metricas(self) -> list[dict[str, Any]]:
        ruta_metricas = paths_mod.ROOT_DIR / "logs" / "metricas.jsonl"
        if not ruta_metricas.exists():
            return []
        metricas: list[dict[str, Any]] = []
        with ruta_metricas.open("r", encoding="utf-8") as f:
            for linea in f:
                linea = linea.strip()
                if not linea:
                    continue
                try:
                    metricas.append(json.loads(linea))
                except json.JSONDecodeError:
                    continue
        return [m for m in metricas if m.get("proyecto") == self.proyecto]

    def metricas_por_modelo(self) -> dict[str, dict[str, Any]]:
        """Agrega métricas por proveedor/modelo."""
        resultado: dict[str, dict[str, Any]] = {}
        for m in self._leer_metricas():
            key = f"{m.get('proveedor', 'unknown')}/{m.get('modelo', 'unknown')}"
            if key not in resultado:
                resultado[key] = {"tokens_in": 0, "tokens_out": 0, "coste_usd": 0.0, "llamadas": 0}
            resultado[key]["tokens_in"] += m.get("tokens_in", 0)
            resultado[key]["tokens_out"] += m.get("tokens_out", 0)
            resultado[key]["coste_usd"] += m.get("coste_usd", 0.0)
            resultado[key]["llamadas"] += 1
        return resultado

    def metricas_por_capitulo(self) -> dict[str, dict[str, Any]]:
        """Agrega métricas por capítulo."""
        resultado: dict[str, dict[str, Any]] = {}
        for m in self._leer_metricas():
            cap = m.get("capitulo") or "sin_capitulo"
            if cap not in resultado:
                resultado[cap] = {"tokens_in": 0, "tokens_out": 0, "coste_usd": 0.0, "llamadas": 0}
            resultado[cap]["tokens_in"] += m.get("tokens_in", 0)
            resultado[cap]["tokens_out"] += m.get("tokens_out", 0)
            resultado[cap]["coste_usd"] += m.get("coste_usd", 0.0)
            resultado[cap]["llamadas"] += 1
        return resultado

    def resumen_productividad(self) -> dict[str, Any]:
        """Devuelve métricas de productividad del proyecto."""
        estado = self.estado_proyecto()
        metricas = self._leer_metricas()
        return {
            "capitulos_completados": estado["capitulos_con_texto"],
            "capitulos_total": estado["capitulos_total"],
            "palabras_totales": estado["palabras_totales"],
            "llamadas_llm": len(metricas),
            "coste_total_usd": round(sum(m.get("coste_usd", 0.0) for m in metricas), 4),
        }

    def resumen_presupuesto_diario(self) -> dict[str, Any]:
        """Devuelve el estado del presupuesto diario global de LLM."""
        return BudgetGuard().estado_hoy()
