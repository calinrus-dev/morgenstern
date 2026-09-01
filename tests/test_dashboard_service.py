"""Tests del cuadro de mandos de producción."""

from __future__ import annotations

from pathlib import Path

import pytest

from herramientas import paths as paths_mod
from herramientas.services import DashboardService, TaskRegistry


@pytest.fixture
def tmp_proyecto(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
    proyecto = "test_ip"
    ruta_proyecto = paths_mod.ruta_proyecto(proyecto)
    caps = [
        ruta_proyecto / "arcos" / "acto_1" / "capitulos" / "01",
        ruta_proyecto / "arcos" / "acto_1" / "capitulos" / "02",
        ruta_proyecto / "arcos" / "acto_2" / "capitulos" / "01",
    ]
    for cap in caps:
        cap.mkdir(parents=True)
    (caps[0] / "texto_v001.md").write_text("Capítulo uno con muchas palabras.", encoding="utf-8")
    (caps[2] / "texto_v001.md").write_text("Capítulo tres.", encoding="utf-8")
    return proyecto


def test_estado_proyecto(tmp_proyecto):
    dashboard = DashboardService(tmp_proyecto)
    estado = dashboard.estado_proyecto()
    assert estado["proyecto"] == tmp_proyecto
    assert estado["capitulos_total"] == 3
    assert estado["capitulos_con_texto"] == 2
    assert estado["capitulos_pendientes"] == 1
    assert estado["palabras_totales"] > 0
    assert estado["progreso_porcentaje"] == pytest.approx(66.7, 0.1)
    assert len(estado["detalle_arcos"]) == 2


def test_estado_proyecto_con_tareas(tmp_proyecto):
    registry = TaskRegistry()
    registry.agregar(tmp_proyecto, "acto_1", "01", modo="escritura", descripcion="x")
    registry.agregar(tmp_proyecto, "acto_1", "02", modo="escritura", descripcion="x")
    registry.aprobar(list(registry.tareas.keys())[0])
    dashboard = DashboardService(tmp_proyecto, task_registry=registry)
    estado = dashboard.estado_proyecto()
    assert estado["tareas_pendientes_aprobadas"] == 1


def test_costes_acumulan_y_persisten(tmp_proyecto):
    dashboard = DashboardService(tmp_proyecto)
    snapshot = dashboard.agregar_coste(100, 50, 0.001)
    assert snapshot.tokens_entrada == 100
    assert snapshot.tokens_salida == 50
    assert snapshot.iteraciones == 1
    assert snapshot.dinero_quemado_usd == 0.001

    # Recarga desde disco
    dashboard2 = DashboardService(tmp_proyecto)
    snapshot2 = dashboard2.resumen_costes()
    assert snapshot2.tokens_total == 150
    assert snapshot2.iteraciones == 1


def test_costes_presupuesto_desde_env(tmp_proyecto, monkeypatch):
    monkeypatch.setenv("LLM_BUDGET_USD", "10.0")
    dashboard = DashboardService(tmp_proyecto)
    snapshot = dashboard.resumen_costes()
    assert snapshot.presupuesto_usd == 10.0
    snapshot.agregar(100, 0, 1.0)
    assert snapshot.porcentaje_presupuesto() == 10.0


def test_registrar_y_agregar_metricas(tmp_proyecto, tmp_path):
    dashboard = DashboardService(tmp_proyecto)
    dashboard.registrar_metrica(
        proveedor="openai",
        modelo="gpt-4o",
        capitulo="acto_1/01",
        tokens_in=100,
        tokens_out=50,
        coste_usd=0.01,
    )
    dashboard.registrar_metrica(
        proveedor="openai",
        modelo="gpt-4o",
        capitulo="acto_1/02",
        tokens_in=200,
        tokens_out=100,
        coste_usd=0.02,
    )

    por_modelo = dashboard.metricas_por_modelo()
    assert "openai/gpt-4o" in por_modelo
    assert por_modelo["openai/gpt-4o"]["llamadas"] == 2
    assert por_modelo["openai/gpt-4o"]["coste_usd"] == pytest.approx(0.03)

    por_cap = dashboard.metricas_por_capitulo()
    assert por_cap["acto_1/01"]["tokens_in"] == 100
    assert por_cap["acto_1/02"]["tokens_in"] == 200

    productividad = dashboard.resumen_productividad()
    assert productividad["llamadas_llm"] == 2
    assert productividad["coste_total_usd"] == pytest.approx(0.03)


def test_costes_json_corrupto_se_reinicia(tmp_proyecto, caplog):
    """Un costes.json corrupto no lanza error: se reinicia el snapshot vacío."""
    dashboard = DashboardService(tmp_proyecto)
    dashboard.agregar_coste(100, 50, 0.001)
    ruta_costes = dashboard._ruta_costes
    assert ruta_costes.exists()
    ruta_costes.write_text("{no es json", encoding="utf-8")

    snapshot = DashboardService(tmp_proyecto).resumen_costes()

    assert snapshot.tokens_entrada == 0
    assert snapshot.iteraciones == 0
    assert any("corrupto" in rec.message for rec in caplog.records)

    # El servicio sigue operativo tras la corrupción.
    snapshot2 = DashboardService(tmp_proyecto).agregar_coste(10, 5, 0.0001)
    assert snapshot2.tokens_entrada == 10
