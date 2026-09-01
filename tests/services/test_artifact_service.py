"""Tests del servicio de artefactos y zona de aislamiento."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from herramientas import paths as paths_mod
from herramientas.services import ArtifactService, ArtifactServiceError
from herramientas.services import artifact_service as artifact_service_mod


class FakeFailingCheckpoint:
    def __init__(self, proyecto: str) -> None:
        self.proyecto = proyecto

    def checkpoint(self, mensaje: str) -> None:
        raise RuntimeError("git no disponible")


@pytest.fixture
def service(tmp_path, monkeypatch):
    """Fixture con un ArtifactService apuntando a tmp_path."""
    monkeypatch.setattr(paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
    return ArtifactService("test_ip")


def test_crear_artefacto_genera_estructura_staging(service, tmp_path):
    artifact = service.crear_artefacto(
        "001_arco",
        "001_cap",
        tipo="redaccion",
        contenido="Texto de prueba",
    )
    assert artifact.proyecto == "test_ip"
    assert artifact.arco == "001_arco"
    assert artifact.capitulo == "001_cap"
    assert artifact.tipo == "redaccion"
    assert artifact.ruta_staging.exists()
    assert (artifact.ruta_staging / "texto.md").read_text(encoding="utf-8") == "Texto de prueba"
    assert (artifact.ruta_staging / "meta.json").exists()


def test_listar_artefactos(service):
    service.crear_artefacto(
        "001_arco",
        "001_cap",
        tipo="redaccion",
        contenido="A",
    )
    service.crear_artefacto(
        "001_arco",
        "002_cap",
        tipo="redaccion",
        contenido="B",
    )
    artefactos = service.listar_artefactos()
    assert len(artefactos) == 2


def test_aplicar_artefacto_crea_version_definitiva(service):
    artifact = service.crear_artefacto(
        "001_arco",
        "001_cap",
        tipo="redaccion",
        contenido="Texto definitivo",
    )
    ruta_destino = service.aplicar(artifact.task_id)
    assert ruta_destino.name == "texto_v001.md"
    assert ruta_destino.read_text(encoding="utf-8") == "Texto definitivo"
    assert not artifact.ruta_staging.exists()


def test_aplicar_incrementa_version(service):
    ruta_cap = paths_mod.ruta_nivel_hoja("test_ip", "001_arco", "001_cap")
    ruta_cap.mkdir(parents=True)
    (ruta_cap / "texto_v001.md").write_text("viejo", encoding="utf-8")

    artifact = service.crear_artefacto(
        "001_arco",
        "001_cap",
        tipo="redaccion",
        contenido="nuevo",
    )
    ruta_destino = service.aplicar(artifact.task_id)
    assert ruta_destino.name == "texto_v002.md"


def test_rechazar_artefacto_borra_staging(service):
    artifact = service.crear_artefacto(
        "001_arco",
        "001_cap",
        tipo="redaccion",
        contenido="Basura",
    )
    service.rechazar(artifact.task_id)
    assert not artifact.ruta_staging.exists()


def test_modificar_guarda_feedback(service):
    artifact = service.crear_artefacto(
        "001_arco",
        "001_cap",
        tipo="redaccion",
        contenido="Borrador",
    )
    ruta_feedback = service.modificar(artifact.task_id, "Añade más tensión")
    assert ruta_feedback.read_text(encoding="utf-8") == "Añade más tensión"


def test_cargar_artefacto_inexistente_lanza_error(service):
    with pytest.raises(ArtifactServiceError):
        service.cargar("no_existe")


def test_aplicar_guarda_snapshot(service):
    artifact = service.crear_artefacto(
        "001_arco",
        "001_cap",
        tipo="redaccion",
        contenido="nuevo",
    )
    service.aplicar(artifact.task_id)
    snapshot_dir = paths_mod.ruta_snapshot_aplicacion("test_ip", artifact.task_id)
    assert snapshot_dir.exists()
    assert (snapshot_dir / "texto.md").read_text(encoding="utf-8") == "nuevo"
    meta = json.loads((snapshot_dir / "meta.json").read_text(encoding="utf-8"))
    assert meta["nueva_version"] == 1


def test_revertir_artefacto_restaura_version_anterior(service):
    ruta_cap = paths_mod.ruta_nivel_hoja("test_ip", "001_arco", "001_cap")
    ruta_cap.mkdir(parents=True)
    (ruta_cap / "texto_v001.md").write_text("original", encoding="utf-8")

    artifact = service.crear_artefacto(
        "001_arco",
        "001_cap",
        tipo="redaccion",
        contenido="cambio",
    )
    service.aplicar(artifact.task_id)
    assert (ruta_cap / "texto_v002.md").read_text(encoding="utf-8") == "cambio"

    ruta_revertida = service.revertir(artifact.task_id)
    assert ruta_revertida.name == "texto_v003.md"
    assert ruta_revertida.read_text(encoding="utf-8") == "original"


def test_revertir_sin_version_anterior_lanza_error(service):
    artifact = service.crear_artefacto(
        "001_arco",
        "001_cap",
        tipo="redaccion",
        contenido="primera",
    )
    service.aplicar(artifact.task_id)
    with pytest.raises(ArtifactServiceError):
        service.revertir(artifact.task_id)


def test_revertir_snapshot_inexistente_lanza_error(service):
    with pytest.raises(ArtifactServiceError):
        service.revertir("no_existe")


def test_artifact_aplica_aunque_git_falle(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """La aplicación de un artefacto no debe fallar si el checkpoint de git falla."""
    monkeypatch.setattr(paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
    monkeypatch.setattr(
        artifact_service_mod,
        "GitCheckpointService",
        FakeFailingCheckpoint,
    )
    service = ArtifactService("test_artifact_svc")
    artifact = service.crear_artefacto(
        "001_arco",
        "001_cap",
        tipo="redaccion",
        contenido="# Capítulo de prueba",
        task_id="tarea_001",
    )

    ruta_destino = service.aplicar("tarea_001")

    assert ruta_destino.exists()
    assert ruta_destino.name == "texto_v001.md"
    assert ruta_destino.read_text(encoding="utf-8") == "# Capítulo de prueba"
    assert not artifact.ruta_staging.exists()


def test_listar_artefactos_omite_meta_corrupto(service, caplog):
    """Un meta.json corrupto no rompe ``listar_artefactos``; se omite."""
    bueno = service.crear_artefacto(
        "001_arco",
        "001_cap",
        tipo="redaccion",
        contenido="A",
    )
    corrupto = service.crear_artefacto(
        "001_arco",
        "002_cap",
        tipo="redaccion",
        contenido="B",
    )
    (corrupto.ruta_staging / "meta.json").write_text("{no es json", encoding="utf-8")

    artefactos = service.listar_artefactos()

    assert [a.task_id for a in artefactos] == [bueno.task_id]
    assert any("ilegible" in rec.message for rec in caplog.records)


def test_cargar_meta_corrupto_lanza_error_controlado(service):
    artifact = service.crear_artefacto(
        "001_arco",
        "001_cap",
        tipo="redaccion",
        contenido="A",
    )
    (artifact.ruta_staging / "meta.json").write_text("{no es json", encoding="utf-8")

    with pytest.raises(ArtifactServiceError):
        service.cargar(artifact.task_id)
