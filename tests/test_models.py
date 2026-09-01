"""Tests de comportamiento para los modelos de datos de servicios."""

from __future__ import annotations

from pathlib import Path

from herramientas.services import (
    Artifact,
    CostSnapshot,
    Task,
    ValidationResult,
)


def test_artifact_to_dict() -> None:
    a = Artifact(
        task_id="t1",
        proyecto="demo",
        slugs=("a", "c"),
        tipo="redaccion",
        ruta_staging=Path("x"),
        ruta_diff=None,
        ruta_meta=Path("y"),
    )
    d = a.to_dict()
    assert d["task_id"] == "t1"
    assert d["ruta_diff"] is None


def test_task_to_dict_roundtrip() -> None:
    t = Task(id="t1", proyecto="demo", slugs=("a", "c"), modo="escritura")
    d = t.to_dict()
    t2 = Task.from_dict(d)
    assert t2.id == t.id


def test_cost_snapshot_porcentaje_sin_presupuesto() -> None:
    cs = CostSnapshot()
    assert cs.porcentaje_presupuesto() == 0.0


def test_cost_snapshot_reasoning_tokens() -> None:
    cs = CostSnapshot()
    cs.agregar(tokens_in=10, tokens_out=5, coste_usd=0.0, tokens_reasoning=3)
    assert cs.tokens_razonamiento == 3
    assert cs.tokens_total == 15


def test_validation_result_bool() -> None:
    assert bool(ValidationResult(ok=True)) is True
    assert bool(ValidationResult(ok=False)) is False
