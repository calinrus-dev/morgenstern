"""
Almacenamiento vectorial embebido con sqlite-vec.

Mantiene los embeddings de los chunks del proyecto en una base SQLite local,
permitiendo búsquedas por similitud sin cargar todo el índice en memoria.
"""

from __future__ import annotations

import contextlib
import logging
import sqlite3
from pathlib import Path
from typing import Any

from herramientas.services.models import Chunk

logger = logging.getLogger("morgenstern.vector_store")

try:
    import sqlite_vec

    SQLITE_VEC_AVAILABLE = True
except ImportError:  # pragma: no cover - entorno sin sqlite-vec
    sqlite_vec = None
    SQLITE_VEC_AVAILABLE = False


class VectorStoreError(Exception):
    """Error controlado del almacenamiento vectorial."""


class VectorStore:
    """Backend vectorial embebido para recuperación semántica."""

    def __init__(self, ruta_db: Path | str, dimension: int | None = None) -> None:
        if not SQLITE_VEC_AVAILABLE:
            raise VectorStoreError("sqlite-vec no está instalado.")
        self.ruta_db = Path(ruta_db)
        self.dimension = dimension
        self._db: sqlite3.Connection | None = None

    def close(self) -> None:
        """Cierra la conexión con la base de datos si existe."""
        if self._db is not None:
            with contextlib.suppress(Exception):
                self._db.close()
            self._db = None

    def __enter__(self) -> VectorStore:
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.close()

    def __del__(self) -> None:
        with contextlib.suppress(Exception):
            self.close()

    def _conectar(self) -> sqlite3.Connection:
        """Abre o reutiliza la conexión SQLite con la extensión cargada."""
        if self._db is None:
            self.ruta_db.parent.mkdir(parents=True, exist_ok=True)
            # check_same_thread=False: el recuperador mueve el I/O pesado a
            # asyncio.to_thread y la conexión puede usarse desde otro hilo.
            # El acceso está serializado por el llamador (una corrutina).
            self._db = sqlite3.connect(str(self.ruta_db), check_same_thread=False)
            self._db.enable_load_extension(True)
            sqlite_vec.load(self._db)
            self._db.enable_load_extension(False)
        return self._db

    def indexar(self, chunks: list[Chunk], embeddings: list[list[float]]) -> None:
        """Reconstruye las tablas vectoriales con los chunks y embeddings dados."""
        if len(chunks) != len(embeddings):
            raise VectorStoreError("chunks y embeddings deben tener la misma longitud")

        if not chunks or not embeddings:
            self.limpiar()
            return

        dimension = self.dimension or len(embeddings[0])
        db = self._conectar()
        self.limpiar(db)

        db.execute(
            "CREATE TABLE chunks ("
            "rowid INTEGER PRIMARY KEY, "
            "ruta TEXT, seccion TEXT, offset INTEGER, texto TEXT, hash_sha256 TEXT)"
        )
        db.execute(f"CREATE VIRTUAL TABLE vec_chunks USING vec0(embedding float[{dimension}])")

        for idx, (chunk, vector) in enumerate(zip(chunks, embeddings, strict=True)):
            db.execute(
                "INSERT INTO chunks(rowid, ruta, seccion, offset, texto, hash_sha256) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (idx, chunk.ruta, chunk.seccion, chunk.offset, chunk.texto, chunk.hash_sha256),
            )
            db.execute(
                "INSERT INTO vec_chunks(rowid, embedding) VALUES (?, ?)",
                (idx, sqlite_vec.serialize_float32(vector)),
            )
        db.commit()

    def buscar(self, query_embedding: list[float], top_k: int = 3) -> dict[str, float]:
        """Devuelve scores por ruta de documento (mayor es más relevante)."""
        db = self._conectar()
        query_bytes = sqlite_vec.serialize_float32(query_embedding)
        rows = db.execute(
            "SELECT c.ruta, v.distance FROM vec_chunks v "
            "JOIN chunks c ON c.rowid = v.rowid "
            "WHERE v.embedding MATCH ? AND k = ? "
            "ORDER BY v.distance",
            (query_bytes, int(top_k)),
        ).fetchall()

        scores: dict[str, float] = {}
        for ruta, distance in rows:
            score = 1.0 / (1.0 + float(distance))
            scores[ruta] = max(scores.get(ruta, 0.0), score)
        return scores

    def esta_sincronizado(self, hashes: dict[str, str]) -> bool:
        """Comprueba si los hashes almacenados coinciden con los archivos actuales."""
        db = self._conectar()
        if not self._tabla_existe(db, "chunks"):
            return False
        rows = db.execute("SELECT ruta, hash_sha256 FROM chunks").fetchall()
        return dict(rows) == hashes

    def limpiar(self, db: sqlite3.Connection | None = None) -> None:
        """Elimina las tablas vectoriales.

        Nunca cierra la conexión: el ciclo de vida de ``self._db`` se gestiona
        exclusivamente con :meth:`close` (o el context manager), para que el
        estado de la conexión sea consistente tras cada operación.
        """
        db = db if db is not None else self._conectar()
        db.execute("DROP TABLE IF EXISTS vec_chunks")
        db.execute("DROP TABLE IF EXISTS chunks")
        db.commit()

    @staticmethod
    def _tabla_existe(db: sqlite3.Connection, nombre: str) -> bool:
        cur = db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
            (nombre,),
        )
        return cur.fetchone() is not None

    def hashes_almacenados(self) -> dict[str, str]:
        """Devuelve el mapping hash por ruta que hay en la base."""
        db = self._conectar()
        if not self._tabla_existe(db, "chunks"):
            return {}
        rows = db.execute("SELECT ruta, hash_sha256 FROM chunks").fetchall()
        return dict(rows)


def vector_store_disponible() -> bool:
    """Indica si sqlite-vec está disponible en el entorno."""
    return SQLITE_VEC_AVAILABLE
