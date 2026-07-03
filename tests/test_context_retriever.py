"""Tests del recuperador de contexto TF-IDF + embeddings."""

from __future__ import annotations

from pathlib import Path

import pytest

from herramientas import paths as paths_mod
from herramientas.services import ContextRetriever
from herramientas.services.embedding_client import MockEmbeddingClient
from herramientas.services.vector_store import vector_store_disponible


@pytest.fixture
def tmp_proyecto(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
    proyecto = "test_ip"
    ruta_proyecto = paths_mod.ruta_proyecto(proyecto)
    (ruta_proyecto / "personajes").mkdir(parents=True)
    (ruta_proyecto / "mundo").mkdir()
    (ruta_proyecto / "personajes" / "hero.md").write_text(
        "# Héroe\n\nEl héroe maneja una espada de fuego y busca venganza.",
        encoding="utf-8",
    )
    (ruta_proyecto / "mundo" / "reinos.md").write_text(
        "# Reinos\n\nEl reino norte está cubierto de hielo eterno.",
        encoding="utf-8",
    )
    return proyecto


@pytest.mark.asyncio
async def test_indexar_crea_indice(tmp_proyecto):
    recuperador = ContextRetriever(tmp_proyecto)
    indice = recuperador.indexar()
    assert indice.n_docs == 2
    assert recuperador._ruta_indice.exists()


@pytest.mark.asyncio
async def test_recuperar_documento_relevante(tmp_proyecto):
    recuperador = ContextRetriever(tmp_proyecto)
    resultados = await recuperador.recuperar("héroe espada", top_k=2)
    assert len(resultados) >= 1
    assert resultados[0].ruta == "personajes/hero.md"
    assert resultados[0].score > 0


@pytest.mark.asyncio
async def test_recuperar_sin_resultados(tmp_proyecto):
    recuperador = ContextRetriever(tmp_proyecto)
    resultados = await recuperador.recuperar("astronomía cuántica", top_k=2)
    assert resultados == []


@pytest.mark.asyncio
async def test_indice_se_actualiza_al_cambiar_archivo(tmp_proyecto):
    recuperador = ContextRetriever(tmp_proyecto)
    recuperador.indexar()

    ruta_nueva = paths_mod.ruta_proyecto(tmp_proyecto) / "nuevo.md"
    ruta_nueva.write_text("# Nuevo\n\nContenido recién agregado.", encoding="utf-8")

    resultados = await recuperador.recuperar("Contenido recién agregado", top_k=3)
    rutas = [r.ruta for r in resultados]
    assert "nuevo.md" in rutas


@pytest.mark.asyncio
async def test_recuperar_con_embeddings(tmp_proyecto):
    cliente = MockEmbeddingClient(dimension=8)
    recuperador = ContextRetriever(tmp_proyecto, embedding_client=cliente)
    resultados = await recuperador.recuperar("héroe espada", top_k=2)
    assert len(resultados) >= 1
    assert resultados[0].ruta == "personajes/hero.md"


@pytest.mark.asyncio
async def test_embedding_index_persiste(tmp_proyecto):
    cliente = MockEmbeddingClient(dimension=8)
    recuperador = ContextRetriever(tmp_proyecto, embedding_client=cliente)
    await recuperador.recuperar("héroe", top_k=2)
    assert recuperador._ruta_embeddings.exists()

    recuperador2 = ContextRetriever(tmp_proyecto, embedding_client=cliente)
    resultados = await recuperador2.recuperar("héroe", top_k=2)
    assert len(resultados) >= 1


@pytest.mark.asyncio
@pytest.mark.skipif(not vector_store_disponible(), reason="sqlite-vec no disponible")
async def test_usa_sqlite_vec_por_defecto(tmp_proyecto, monkeypatch):
    monkeypatch.delenv("MORGENSTERN_USE_SQLITE_VEC", raising=False)
    cliente = MockEmbeddingClient(dimension=8)
    recuperador = ContextRetriever(tmp_proyecto, embedding_client=cliente)
    assert recuperador._vector_store is not None
    resultados = await recuperador.recuperar("héroe espada", top_k=2)
    assert len(resultados) >= 1
    assert resultados[0].ruta == "personajes/hero.md"


@pytest.mark.asyncio
async def test_usa_json_cuando_sqlite_vec_desactivado(tmp_proyecto, monkeypatch):
    monkeypatch.setenv("MORGENSTERN_USE_SQLITE_VEC", "false")
    cliente = MockEmbeddingClient(dimension=8)
    recuperador = ContextRetriever(tmp_proyecto, embedding_client=cliente)
    assert recuperador._vector_store is None
    resultados = await recuperador.recuperar("héroe espada", top_k=2)
    assert len(resultados) >= 1
    assert resultados[0].ruta == "personajes/hero.md"
