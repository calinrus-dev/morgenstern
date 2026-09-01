"""
Recuperador de contexto para el agente MORGENSTERN.

Indexa archivos Markdown del proyecto con un motor de búsqueda por relevancia
TF-IDF ligero (sin dependencias de ML). Antes de cada consulta al agente,
recupera los fragmentos más relevantes del proyecto para enriquecer el prompt.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import math
import os
import re
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from herramientas import paths as paths_mod
from herramientas.paths import ruta_memoria
from herramientas.services.embedding_client import EmbeddingClient, EmbeddingClientError
from herramientas.services.models import Chunk, EmbeddingIndex
from herramientas.services.vector_store import VectorStore, vector_store_disponible
from herramientas.utils.hash_utils import hash_contenido

logger = logging.getLogger("morgenstern.context_retriever")

STOPWORDS_ES = frozenset(
    {
        # artículos
        "al", "alguna", "algunas", "algo", "alguno", "algunos", "ante", "antes",
        "aquella", "aquellas", "aquello", "aquellos", "aquel", "aqui",
        "cabe", "cada", "cual", "cuales", "cualesquiera", "cualquiera", "cualquieras",
        "cuando", "cuanta", "cuantas", "cuanto", "cuantos", "como", "cómo",
        "de", "del", "desde", "donde",
        "el", "ella", "ellas", "ello", "ellos", "en", "entre", "era", "erais",
        "eran", "eras", "eres", "es", "esa", "esas", "ese", "eso", "esos", "esta",
        "estaba", "estabais", "estaban", "estabas", "estad", "estada", "estadas",
        "estado", "estados", "estamos", "estando", "estar", "estaremos", "estará",
        "estarán", "estarás", "estaré", "estaréis", "estaría", "estaríais",
        "estaríamos", "estarían", "estarías", "estas", "este", "estemos", "esto",
        "estos", "estoy", "estuve", "estuviera", "estuvierais", "estuvieran",
        "estuvieras", "estuvieron", "estuviese", "estuvieseis", "estuviesen",
        "estuvieses", "estuvimos", "estuviste", "estuvisteis", "estuviéramos",
        "estuviésemos", "estuvo",
        "fue", "fuera", "fuerais", "fueran", "fueras", "fueron", "fuese",
        "fueseis", "fuesen", "fueses", "fui", "fuimos", "fuiste", "fuisteis",
        "ha", "habida", "habidas", "habido", "habidos", "habiendo", "habremos",
        "habrá", "habrán", "habrás", "habré", "habréis", "habría", "habríais",
        "habríamos", "habrían", "habrías", "han", "has", "hasta", "hay", "haya",
        "hayamos", "hayan", "hayas", "hayáis", "he", "hemos", "hube", "hubiera",
        "hubierais", "hubieran", "hubieras", "hubieron", "hubiese", "hubieseis",
        "hubiesen", "hubieses", "hubimos", "hubiste", "hubisteis", "hubiéramos",
        "hubiésemos", "hubo",
        "la", "las", "le", "les", "lo", "los",
        "me", "mi", "mis", "mí", "mía", "mías", "mío", "míos", "mucho", "muchos",
        "muy", "más",
        "nada", "ni", "no", "nos", "nosotras", "nosotros", "nuestra", "nuestras",
        "nuestro", "nuestros",
        "o", "os", "otra", "otras", "otro", "otros",
        "para", "pero", "poco", "por", "porque", "pues",
        "que", "quien", "quienes", "qué",
        "se", "sea", "seamos", "sean", "seas", "seremos", "será", "serán", "serás",
        "seré", "seréis", "sería", "seríais", "seríamos", "serían", "serías",
        "sido", "siendo", "sin", "sino", "sobre", "sois", "somos", "son", "soy",
        "su", "sus", "suya", "suyas", "suyo", "suyos", "sí",
        "tambien", "también", "tanto", "tantos", "te", "tendremos", "tendrá",
        "tendrán", "tendrás", "tendré", "tendréis", "tendría", "tendríais",
        "tendríamos", "tendrían", "tendrías", "tened", "tenemos", "tenga",
        "tengamos", "tengan", "tengas", "tengo", "tengáis", "tenida", "tenidas",
        "tenido", "tenidos", "teniendo", "tenéis", "tenía", "teníais", "teníamos",
        "tenían", "tenías", "ti", "tiene", "tienen", "tienes", "todo", "todos",
        "tu", "tus", "tuve", "tuviera", "tuvierais", "tuvieran", "tuvieras",
        "tuvieron", "tuviese", "tuvieseis", "tuviesen", "tuvieses", "tuvimos",
        "tuviste", "tuvisteis", "tuviéramos", "tuviésemos", "tuvo", "tuya",
        "tuyas", "tuyo", "tuyos", "tú",
        "un", "una", "uno", "unos", "vosotras", "vosotros", "vuestra",
        "vuestras", "vuestro", "vuestros",
        "y", "ya", "yo", "él", "éramos",
    }
)

TOKEN_PATTERN = re.compile(r"\b[a-záéíóúüñ0-9]{3,}\b")


class ContextRetrieverError(Exception):
    """Error controlado del recuperador de contexto."""


@dataclass
class RetrievalResult:
    """Un documento recuperado con score y fragmento."""

    ruta: str
    score: float
    fragmento: str
    titulo: str = ""


@dataclass
class SearchIndex:
    """Índice invertido TF-IDF para un proyecto."""

    documentos: dict[str, dict[str, Any]] = field(default_factory=dict)
    idf: dict[str, float] = field(default_factory=dict)
    n_docs: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "documentos": self.documentos,
            "idf": self.idf,
            "n_docs": self.n_docs,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SearchIndex:
        return cls(
            documentos=data.get("documentos", {}),
            idf=data.get("idf", {}),
            n_docs=data.get("n_docs", 0),
        )


class ContextRetriever:
    """Recupera contexto relevante de un proyecto mediante TF-IDF + embeddings."""

    MAX_FRAGMENT_CHARS = 1_500
    CHUNK_MAX_TOKENS = 512
    CHUNK_OVERLAP_TOKENS = 64
    TOKENS_POR_CARACTER = 0.25

    def __init__(
        self,
        proyecto: str,
        embedding_client: EmbeddingClient | None = None,
    ) -> None:
        self.proyecto = proyecto
        self._ruta_proyecto = paths_mod.ruta_proyecto(proyecto)
        self._ruta_memoria = ruta_memoria(proyecto)
        self._ruta_indice = self._ruta_memoria / "indice_tfidf.json"
        self._ruta_embeddings = self._ruta_memoria / "indice_embeddings.json"
        self._ruta_vector_db = self._ruta_memoria / "vectores.db"
        self._indice: SearchIndex | None = None
        self._embedding_client = embedding_client
        self._embedding_modelo = "none"
        if self._embedding_client is not None:
            self._embedding_modelo = getattr(self._embedding_client, "modelo", "custom")
        self._vector_store: VectorStore | None = None
        if self._usar_sqlite_vec():
            self._vector_store = VectorStore(self._ruta_vector_db)

    def close(self) -> None:
        """Libera la conexión del vector store si está activa."""
        if self._vector_store is not None:
            self._vector_store.close()

    def __del__(self) -> None:
        with contextlib.suppress(Exception):
            self.close()

    def indexar(self) -> SearchIndex:
        """Reconstruye el índice TF-IDF desde los archivos Markdown del proyecto."""
        documentos: dict[str, dict[str, Any]] = {}
        df: dict[str, int] = {}
        archivos = sorted(self._ruta_proyecto.rglob("*.md"))

        for ruta in archivos:
            rel = str(ruta.relative_to(self._ruta_proyecto)).replace("\\", "/")
            try:
                texto = ruta.read_text(encoding="utf-8")
            except Exception as exc:
                logger.warning("No se pudo indexar '%s': %s", ruta, exc)
                continue
            tokens = self._tokenizar(texto)
            if not tokens:
                continue
            tf = self._calcular_tf(tokens)
            for termino in tf:
                df[termino] = df.get(termino, 0) + 1
            documentos[rel] = {
                "tf": tf,
                "mtime": ruta.stat().st_mtime,
                "longitud": len(tokens),
                "fragmento": self._extraer_fragmento(texto),
                "titulo": self._extraer_titulo(texto),
            }

        n_docs = len(documentos)
        idf = {termino: math.log((n_docs + 1) / (frec + 1)) + 1 for termino, frec in df.items()}

        indice = SearchIndex(documentos=documentos, idf=idf, n_docs=n_docs)
        self._guardar_indice(indice)
        self._indice = indice
        return indice

    async def recuperar(self, query: str, top_k: int = 3) -> list[RetrievalResult]:
        """Devuelve los documentos más relevantes para la consulta."""
        # La carga/reconstrucción del índice hace I/O pesado sobre todos los
        # .md del proyecto: se ejecuta fuera del bucle de eventos.
        indice = await asyncio.to_thread(self._cargar_o_indexar)
        if not indice.documentos:
            return []

        if self._embedding_client is not None:
            desfasado = await asyncio.to_thread(self._embedding_index_desfasado)
            if desfasado:
                with contextlib.suppress(EmbeddingClientError):
                    await self.actualizar_embeddings()

        candidatos_tfidf = self._recuperar_por_tfidf(query, top_k * 2)
        candidatos_emb: dict[str, float] = {}
        if self._embedding_client is not None:
            try:
                candidatos_emb = await self._recuperar_por_embeddings(query, top_k * 2)
            except EmbeddingClientError:
                candidatos_emb = {}

        fusionados = self._fusionar_rrf(candidatos_tfidf, candidatos_emb, top_k)
        resultados: list[RetrievalResult] = []
        for ruta, score in fusionados:
            doc = indice.documentos.get(ruta)
            if doc is None:
                # El índice de embeddings cubre todos los .md, pero el TF-IDF
                # omite archivos sin tokens válidos: se degrada con valores
                # por defecto en lugar de romper con KeyError.
                logger.debug(
                    "Documento '%s' devuelto por embeddings sin entrada TF-IDF.", ruta
                )
                doc = {}
            resultados.append(
                RetrievalResult(
                    ruta=ruta,
                    score=round(score, 4),
                    fragmento=doc.get("fragmento", ""),
                    titulo=doc.get("titulo", ""),
                )
            )
        return resultados

    def _cargar_o_indexar(self) -> SearchIndex:
        """Carga el índice si existe y no está desfasado; si no, lo reconstruye."""
        if self._indice is not None and not self._indice_desfasado(self._indice):
            return self._indice

        if self._ruta_indice.exists():
            try:
                data = json.loads(self._ruta_indice.read_text(encoding="utf-8"))
                indice = SearchIndex.from_dict(data)
                if not self._indice_desfasado(indice):
                    self._indice = indice
                    return indice
            except Exception as exc:
                logger.warning(
                    "Índice TF-IDF corrupto en %s (%s); se reconstruye.",
                    self._ruta_indice,
                    exc,
                )

        return self.indexar()

    def _indice_desfasado(self, indice: SearchIndex) -> bool:
        """Devuelve True si cambió la colección de archivos desde la indexación."""
        archivos_actuales = list(self._ruta_proyecto.rglob("*.md"))
        if len(archivos_actuales) != indice.n_docs:
            return True
        for rel, meta in indice.documentos.items():
            ruta = self._ruta_proyecto / rel
            if not ruta.exists():
                return True
            if ruta.stat().st_mtime != meta.get("mtime", 0):
                return True
        return self._embedding_client is not None and self._embedding_index_desfasado()

    def _embedding_index_desfasado(self) -> bool:
        """Devuelve True si el índice de embeddings no coincide con los archivos actuales."""
        if self._vector_store is not None:
            return not self._vector_store.esta_sincronizado(self._hashes_actuales())

        index = self._cargar_embedding_index()
        if index is None:
            return True
        if index.modelo != self._embedding_modelo:
            return True
        hashes_index = {c.ruta: c.hash_sha256 for c in index.chunks}
        return self._hashes_actuales() != hashes_index

    def _hashes_actuales(self) -> dict[str, str]:
        """Calcula hashes de todos los archivos Markdown del proyecto."""
        hashes: dict[str, str] = {}
        for ruta in sorted(self._ruta_proyecto.rglob("*.md")):
            rel = str(ruta.relative_to(self._ruta_proyecto)).replace("\\", "/")
            try:
                texto = ruta.read_text(encoding="utf-8")
            except Exception as exc:
                logger.warning("No se pudo hashear '%s': %s", ruta, exc)
                continue
            hashes[rel] = hash_contenido(texto)
        return hashes

    def _usar_sqlite_vec(self) -> bool:
        """Determina si se usa sqlite-vec como backend de embeddings."""
        if os.getenv("MORGENSTERN_USE_SQLITE_VEC", "true").lower() == "false":
            return False
        return vector_store_disponible()

    def _guardar_indice(self, indice: SearchIndex) -> None:
        """Persiste el índice en disco."""
        self._ruta_indice.parent.mkdir(parents=True, exist_ok=True)
        self._ruta_indice.write_text(
            json.dumps(indice.to_dict(), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    def _recuperar_por_tfidf(self, query: str, top_k: int) -> dict[str, float]:
        """Devuelve scores TF-IDF por ruta de documento."""
        indice = self._indice
        if indice is None:
            return {}
        tokens_query = self._tokenizar(query)
        if not tokens_query:
            return {}
        tf_query = self._calcular_tf(tokens_query)
        scores: dict[str, float] = {}
        for ruta, doc in indice.documentos.items():
            tf_doc = doc.get("tf", {})
            score = 0.0
            for termino, tfq in tf_query.items():
                if termino in tf_doc:
                    idf = indice.idf.get(termino, 1.0)
                    score += tfq * tf_doc[termino] * (idf**2)
            if score > 0:
                scores[ruta] = score
        return dict(sorted(scores.items(), key=lambda x: x[1], reverse=True)[:top_k])

    async def _recuperar_por_embeddings(self, query: str, top_k: int) -> dict[str, float]:
        """Devuelve scores de similitud por ruta de documento."""
        if self._embedding_client is None:
            raise RuntimeError("Embedding client no inicializado")
        try:
            vectores_query = await self._embedding_client.embed([query])
            if not vectores_query:
                return {}
            vec_q = vectores_query[0]

            if self._vector_store is not None:
                return self._vector_store.buscar(vec_q, top_k=top_k)

            index = self._cargar_embedding_index()
            if index is None or not index.chunks or not index.embeddings:
                return {}

            vec_arr = np.array(vec_q, dtype=np.float32)
            matriz = np.array(index.embeddings, dtype=np.float32)
            similitudes = matriz @ vec_arr
            mejores = sorted(
                enumerate(similitudes.tolist()),
                key=lambda x: x[1],
                reverse=True,
            )[:top_k]

            # Agregar por ruta, conservando la máxima similitud por documento.
            scores: dict[str, float] = {}
            for idx, score in mejores:
                ruta = index.chunks[idx].ruta
                scores[ruta] = max(scores.get(ruta, 0.0), score)
            return scores
        finally:
            self.close()

    @staticmethod
    def _fusionar_rrf(
        tfidf: dict[str, float],
        embeddings: dict[str, float],
        top_k: int,
        k: int = 60,
    ) -> list[tuple[str, float]]:
        """Fusiona rankings con Reciprocal Rank Fusion."""
        scores: dict[str, float] = {}
        for rank, (ruta, _) in enumerate(sorted(tfidf.items(), key=lambda x: x[1], reverse=True)):
            scores[ruta] = scores.get(ruta, 0.0) + 1.0 / (k + rank + 1)
        for rank, (ruta, _) in enumerate(
            sorted(embeddings.items(), key=lambda x: x[1], reverse=True)
        ):
            scores[ruta] = scores.get(ruta, 0.0) + 1.0 / (k + rank + 1)
        return sorted(scores.items(), key=lambda x: x[1], reverse=True)[:top_k]

    async def actualizar_embeddings(self) -> None:
        """Reconstruye el índice de embeddings a partir de los archivos actuales."""
        if self._embedding_client is None:
            raise RuntimeError("Embedding client no inicializado")
        try:
            chunks = self._construir_chunks()

            if not chunks:
                if self._vector_store is not None:
                    self._vector_store.limpiar()
                index = EmbeddingIndex(modelo=self._embedding_modelo, chunks=[], embeddings=[])
                self._guardar_embedding_index(index)
                return

            textos = [c.texto for c in chunks]
            embeddings = await self._embedding_client.embed(textos)

            if self._vector_store is not None:
                self._vector_store.indexar(chunks, embeddings)

            # Mantener también el JSON legacy como respaldo.
            index = EmbeddingIndex(
                modelo=self._embedding_modelo,
                chunks=chunks,
                embeddings=embeddings,
            )
            self._guardar_embedding_index(index)
        finally:
            self.close()

    def _construir_chunks(self) -> list[Chunk]:
        """Genera chunks desde los archivos Markdown del proyecto."""
        chunks: list[Chunk] = []
        for ruta in sorted(self._ruta_proyecto.rglob("*.md")):
            rel = str(ruta.relative_to(self._ruta_proyecto)).replace("\\", "/")
            try:
                texto = ruta.read_text(encoding="utf-8")
            except Exception as exc:
                logger.warning("No se pudo chunquear '%s': %s", ruta, exc)
                continue
            chunks.extend(self._chunk_documento(texto, rel))
        return chunks

    def _chunk_documento(self, texto: str, ruta_rel: str) -> list[Chunk]:
        """Divide un documento en chunks por secciones y tamaño."""
        secciones = re.split(r"\n(?=##\s)", texto)
        chunks: list[Chunk] = []
        offset = 0
        max_chars = int(self.CHUNK_MAX_TOKENS / self.TOKENS_POR_CARACTER)
        overlap_chars = int(self.CHUNK_OVERLAP_TOKENS / self.TOKENS_POR_CARACTER)
        for seccion in secciones:
            seccion = seccion.strip()
            if not seccion:
                continue
            if len(seccion) <= max_chars:
                chunks.append(
                    Chunk(
                        ruta=ruta_rel,
                        seccion=self._extraer_titulo(seccion) or "",
                        offset=offset,
                        texto=seccion,
                        hash_sha256=hash_contenido(seccion),
                    )
                )
                offset += len(seccion)
                continue
            # Partir secciones largas en ventanas con solapamiento.
            inicio = 0
            while inicio < len(seccion):
                fin = min(inicio + max_chars, len(seccion))
                fragmento = seccion[inicio:fin]
                chunks.append(
                    Chunk(
                        ruta=ruta_rel,
                        seccion=self._extraer_titulo(seccion) or "",
                        offset=offset + inicio,
                        texto=fragmento,
                        hash_sha256=hash_contenido(fragmento),
                    )
                )
                if fin == len(seccion):
                    break
                inicio = fin - overlap_chars
            offset += len(seccion)
        return chunks

    def _cargar_embedding_index(self) -> EmbeddingIndex | None:
        if not self._ruta_embeddings.exists():
            return None
        try:
            data = json.loads(self._ruta_embeddings.read_text(encoding="utf-8"))
            return EmbeddingIndex.from_dict(data)
        except Exception:
            return None

    def _guardar_embedding_index(self, index: EmbeddingIndex) -> None:
        self._ruta_embeddings.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._ruta_embeddings.with_suffix(".tmp")
        tmp.write_text(json.dumps(index.to_dict(), ensure_ascii=False), encoding="utf-8")
        tmp.replace(self._ruta_embeddings)

    @staticmethod
    def _tokenizar(texto: str) -> list[str]:
        """Tokeniza en palabras minúsculas, filtrando stopwords."""
        tokens = TOKEN_PATTERN.findall(texto.lower())
        return [t for t in tokens if t not in STOPWORDS_ES]

    @staticmethod
    def _calcular_tf(tokens: list[str]) -> dict[str, float]:
        """Calcula frecuencias de término normalizadas."""
        if not tokens:
            return {}
        total = len(tokens)
        tf: dict[str, int] = {}
        for t in tokens:
            tf[t] = tf.get(t, 0) + 1
        return {t: freq / total for t, freq in tf.items()}

    @staticmethod
    def _extraer_titulo(texto: str) -> str:
        """Extrae la primera línea de encabezado # si existe."""
        for linea in texto.splitlines():
            linea = linea.strip()
            if linea.startswith("# "):
                return linea[2:].strip()
        return ""

    @staticmethod
    def _extraer_fragmento(texto: str) -> str:
        """Devuelve un fragmento inicial del texto truncado."""
        if len(texto) <= ContextRetriever.MAX_FRAGMENT_CHARS:
            return texto
        return texto[: ContextRetriever.MAX_FRAGMENT_CHARS] + "\n\n[...]"
