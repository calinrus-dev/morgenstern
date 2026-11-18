"""Tests para ManifestManager."""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path

import pytest

from herramientas import paths as paths_mod
from herramientas.services import DistributionManifest, ManifestManager


@pytest.fixture
def manager(tmp_path, monkeypatch):
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
    return ManifestManager("test")


def test_cargar_crea_manifest_vacio(manager):
    manifest = manager.cargar()
    assert manifest.hash_por_capitulo == {}


def test_guardar_y_cargar(manager):
    manifest = DistributionManifest(
        hash_por_nivel={"001_cap": "hash"},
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


def test_cargar_json_corrupto_loguea_warning(manager, caplog):
    manager.ruta.parent.mkdir(parents=True, exist_ok=True)
    manager.ruta.write_text("no es json", encoding="utf-8")
    with caplog.at_level(logging.WARNING, logger="morgenstern.services.manifest_manager"):
        manifest = manager.cargar()
    assert manifest.hash_por_capitulo == {}
    assert any("corrupto" in rec.message for rec in caplog.records)


def test_actualizar_bajo_lock_persiste_mutacion(manager):
    def _mutar(manifest: DistributionManifest) -> None:
        manifest.hash_audio = "abc"

    resultado = manager.actualizar_bajo_lock(_mutar)
    assert resultado.hash_audio == "abc"
    assert manager.cargar().hash_audio == "abc"


def test_actualizar_bajo_lock_no_guarda_si_el_mutador_falla(manager):
    manager.guardar(DistributionManifest(hash_por_nivel={}, hash_epub="previo"))

    def _fallar(manifest: DistributionManifest) -> None:
        manifest.hash_epub = "roto"
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError, match="boom"):
        manager.actualizar_bajo_lock(_fallar)
    assert manager.cargar().hash_epub == "previo"


@pytest.mark.asyncio
async def test_actualizar_bajo_lock_concurrencia_no_pierde_actualizaciones(manager):
    """Dos corrutinas que mutan campos distintos persisten ambos cambios."""

    def _mutar_audio(manifest: DistributionManifest) -> None:
        manifest.hash_audio = "hash_audio"

    def _mutar_video(manifest: DistributionManifest) -> None:
        manifest.hash_video = "hash_video"

    await asyncio.gather(
        asyncio.to_thread(manager.actualizar_bajo_lock, _mutar_audio),
        asyncio.to_thread(manager.actualizar_bajo_lock, _mutar_video),
    )
    manifest = manager.cargar()
    assert manifest.hash_audio == "hash_audio"
    assert manifest.hash_video == "hash_video"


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
    manifest = DistributionManifest(hash_por_nivel={})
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
    manifest = DistributionManifest(hash_por_nivel={}, hash_epub="hash")
    ruta = manager.ruta.parent / "test.epub"
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_bytes(b"edicion original")
    assert not manager.epub_actualizado(manifest, ruta, "hash")  # Manifiesto antiguo.
    manifest.hash_archivo_epub = manager.hash_archivo(ruta)
    assert manager.epub_actualizado(manifest, ruta, "hash")
    assert not manager.epub_actualizado(manifest, ruta, "otro")
    ruta.write_bytes(b"edicion distinta")
    assert not manager.epub_actualizado(manifest, ruta, "hash")


def test_construir_grafo():
    slugs = [("001_arco", "001_cap"), ("001_arco", "002_cap"), ("002_arco", "001_cap")]
    grafo = ManifestManager.construir_grafo(slugs)
    assert grafo == {
        "001_arco/001_cap": ["001_arco"],
        "001_arco/002_cap": ["001_arco"],
        "002_arco/001_cap": ["002_arco"],
    }


def test_niveles_desactualizados_por_hash():
    manifest = DistributionManifest(
        hash_por_nivel={"a/b": "old", "a": "same"},
        grafo_dependencias={"a/b": ["a"]},
    )
    desactualizados = ManifestManager("").niveles_desactualizados(
        manifest, {"a/b": "new", "a": "same"}
    )
    assert desactualizados == {"a/b"}


def test_niveles_desactualizados_por_dependencia():
    manifest = DistributionManifest(
        hash_por_nivel={"a/b": "same", "a": "old"},
        grafo_dependencias={"a/b": ["a"]},
    )
    desactualizados = ManifestManager("").niveles_desactualizados(
        manifest, {"a/b": "same", "a": "new"}
    )
    assert desactualizados == {"a/b", "a"}


def test_actualizar_guarda_grafo(manager):
    manifest = DistributionManifest(hash_por_nivel={})
    grafo = {"a/b": ["a"]}
    manager.actualizar(manifest, grafo_dependencias=grafo)
    assert manifest.grafo_dependencias == grafo
