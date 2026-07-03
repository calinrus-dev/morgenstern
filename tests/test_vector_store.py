"""Tests del almacenamiento vectorial con sqlite-vec."""

from __future__ import annotations

from pathlib import Path

import pytest

from herramientas.services.models import Chunk
from herramientas.services.vector_store import VectorStore, vector_store_disponible

pytestmark = pytest.mark.skipif(
    not vector_store_disponible(), reason="sqlite-vec no está instalado"
)


@pytest.fixture
def tmp_db(tmp_path: Path) -> Path:
    return tmp_path / "vectores.db"


def test_indexar_y_buscar(tmp_db: Path) -> None:
    store = VectorStore(tmp_db, dimension=3)
    chunks = [
        Chunk(ruta="a.md", seccion="", offset=0, texto="gato negro", hash_sha256="h1"),
        Chunk(ruta="b.md", seccion="", offset=0, texto="perro blanco", hash_sha256="h2"),
    ]
    embeddings = [
        [1.0, 0.0, 0.0],
        [0.0, 1.0, 0.0],
    ]
    store.indexar(chunks, embeddings)

    resultados = store.buscar([1.0, 0.1, 0.0], top_k=2)

    assert "a.md" in resultados
    assert resultados["a.md"] > resultados["b.md"]


def test_esta_sincronizado(tmp_db: Path) -> None:
    store = VectorStore(tmp_db, dimension=2)
    chunks = [Chunk(ruta="a.md", seccion="", offset=0, texto="x", hash_sha256="h1")]
    store.indexar(chunks, [[1.0, 0.0]])

    assert store.esta_sincronizado({"a.md": "h1"}) is True
    assert store.esta_sincronizado({"a.md": "h2"}) is False
    assert store.esta_sincronizado({"a.md": "h1", "b.md": "h2"}) is False


def test_limpiar_borra_tablas(tmp_db: Path) -> None:
    store = VectorStore(tmp_db, dimension=2)
    store.indexar([], [])
    store.limpiar()
    assert store._tabla_existe(store._conectar(), "chunks") is False


def test_indexar_vacio_limpia(tmp_db: Path) -> None:
    store = VectorStore(tmp_db, dimension=2)
    store.indexar([], [])
    assert store._tabla_existe(store._conectar(), "chunks") is False


def test_hashes_almacenados(tmp_db: Path) -> None:
    store = VectorStore(tmp_db, dimension=2)
    chunks = [Chunk(ruta="a.md", seccion="", offset=0, texto="x", hash_sha256="h1")]
    store.indexar(chunks, [[1.0, 0.0]])
    assert store.hashes_almacenados() == {"a.md": "h1"}


def test_close_libera_conexion(tmp_db: Path) -> None:
    store = VectorStore(tmp_db, dimension=2)
    store.indexar([], [])
    store.close()
    assert store._db is None


def test_context_manager_cierra_conexion(tmp_db: Path) -> None:
    with VectorStore(tmp_db, dimension=2) as store:
        store.indexar([], [])
    assert store._db is None
