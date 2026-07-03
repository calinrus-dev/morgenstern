"""Tests para ManifestManager."""

from __future__ import annotations

from pathlib import Path

import pytest

from herramientas import paths as paths_mod
from herramientas.services.manifest_manager import ManifestManager
from herramientas.services.models import DistributionManifest


@pytest.fixture
def manager(tmp_path, monkeypatch):
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
    return ManifestManager("test")


def test_cargar_crea_manifest_vacio(manager):
    manifest = manager.cargar()
    assert manifest.hash_por_capitulo == {}


def test_guardar_y_cargar(manager):
    manifest = DistributionManifest(
        hash_por_capitulo={"001_cap": "hash"},
        hash_audio="abc",
        hash_video="def",
        hash_epub="ghi",
    )
    manager.guardar(manifest)
    cargado = manager.cargar()
    assert cargado.hash_audio == "abc"
    assert cargado.hash_video == "def"
    assert cargado.hash_epub == "ghi"
    assert cargado.hash_por_capitulo == {"001_cap": "hash"}


def test_cargar_recupera_de_json_corrupto(manager):
    manager.ruta.parent.mkdir(parents=True, exist_ok=True)
    manager.ruta.write_text("no es json", encoding="utf-8")
    manifest = manager.cargar()
    assert manifest.hash_por_capitulo == {}


def test_hash_texto(manager):
    h1 = ManifestManager.hash_texto("hola")
    h2 = ManifestManager.hash_texto("hola")
    assert h1 == h2
    assert h1 != ManifestManager.hash_texto("adios")


def test_hash_archivo(manager, tmp_path):
    ruta = tmp_path / "archivo.txt"
    ruta.write_text("contenido", encoding="utf-8")
    assert ManifestManager.hash_archivo(ruta) is not None
    assert ManifestManager.hash_archivo(Path("no_existe")) is None


def test_actualizadores(manager):
    manifest = DistributionManifest(hash_por_capitulo={})
    manifest = manager.actualizar(
        manifest,
        hash_por_capitulo={"a": "b"},
        hash_audio="x",
        hash_video="y",
        hash_epub="z",
    )
    assert manifest.hash_por_capitulo == {"a": "b"}
    assert manifest.hash_audio == "x"
    assert manifest.hash_video == "y"
    assert manifest.hash_epub == "z"


def test_epub_actualizado(manager):
    manifest = DistributionManifest(hash_por_capitulo={}, hash_epub="hash")
    ruta = manager.ruta.parent / "test.epub"
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text("", encoding="utf-8")
    assert manager.epub_actualizado(manifest, ruta, "hash")
    assert not manager.epub_actualizado(manifest, ruta, "otro")
