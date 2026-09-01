"""Clientes de embeddings para recuperación semántica de contexto."""

from __future__ import annotations

import logging
import os
from abc import ABC, abstractmethod
from typing import Any, cast

import httpx
import numpy as np
from tenacity import (
    AsyncRetrying,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential,
    wait_random,
)

logger = logging.getLogger("morgenstern.embeddings")


def _es_error_transitorio_httpx(exc: BaseException) -> bool:
    if isinstance(exc, (httpx.ConnectError, httpx.TimeoutException, httpx.NetworkError)):
        return True
    if isinstance(exc, httpx.HTTPStatusError):
        status = exc.response.status_code
        return status >= 500 or status == 429
    return False


def _es_error_transitorio_openai(exc: BaseException) -> bool:
    from openai import APIConnectionError, APIError, RateLimitError

    if isinstance(exc, (RateLimitError, APIConnectionError)):
        return True
    if isinstance(exc, APIError):
        status = getattr(exc, "status_code", None) or getattr(exc, "status", None)
        if isinstance(status, int) and status >= 500:
            return True
    return False


def _retry_policy_embeddings(max_retries: int, predicate: Any) -> AsyncRetrying:
    return AsyncRetrying(
        stop=stop_after_attempt(max_retries),
        wait=wait_exponential(multiplier=1.5, min=1, max=30) + wait_random(0, 1),
        retry=retry_if_exception(predicate),
        reraise=True,
    )


class EmbeddingClientError(Exception):
    """Error controlado del cliente de embeddings."""


class EmbeddingClient(ABC):
    """Interfaz para generar embeddings de textos."""

    @abstractmethod
    async def embed(self, textos: list[str]) -> list[list[float]]:
        """Devuelve una lista de vectores de embeddings."""

    async def aclose(self) -> None:
        """Cierra recursos de red retenidos (no-op por defecto)."""
        return None

    async def __aenter__(self) -> EmbeddingClient:
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        await self.aclose()

    def _normalizar(self, vectores: list[list[float]]) -> list[list[float]]:
        """Normaliza vectores a longitud unitaria para similitud coseno."""
        arr = np.array(vectores, dtype=np.float32)
        normas = np.linalg.norm(arr, axis=1, keepdims=True)
        normas[normas == 0] = 1.0
        arr = arr / normas
        return cast(list[list[float]], arr.tolist())


class APIEmbeddingClient(EmbeddingClient):
    """Cliente de embeddings usando la API de OpenAI (compatible con Kimi)."""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        modelo: str | None = None,
        max_retries: int | None = None,
    ) -> None:
        self.api_key = api_key or os.getenv("EMBEDDING_API_KEY") or os.getenv("OPENAI_API_KEY")
        self.base_url = base_url or os.getenv("EMBEDDING_BASE_URL")
        self.modelo = modelo or os.getenv("EMBEDDING_MODEL", "text-embedding-3-small")
        self.max_retries = max_retries or int(os.getenv("EMBEDDING_MAX_RETRIES", "3"))
        self._cliente: Any | None = None

    async def aclose(self) -> None:
        """Cierra el cliente OpenAI subyacente si fue creado."""
        if self._cliente is not None:
            await self._cliente.close()
            self._cliente = None

    async def embed(self, textos: list[str]) -> list[list[float]]:
        if not self.api_key:
            raise EmbeddingClientError("No se encontró EMBEDDING_API_KEY ni OPENAI_API_KEY.")
        if self._cliente is None:
            from openai import AsyncOpenAI

            self._cliente = AsyncOpenAI(api_key=self.api_key, base_url=self.base_url)
        modelo = self.modelo or "text-embedding-3-small"

        async for attempt in _retry_policy_embeddings(
            self.max_retries, _es_error_transitorio_openai
        ):
            with attempt:
                respuesta = await self._cliente.embeddings.create(
                    input=textos,
                    model=modelo,
                )
                vectores = cast(list[list[float]], [item.embedding for item in respuesta.data])
                return self._normalizar(vectores)
        raise EmbeddingClientError("No se pudo obtener embeddings tras reintentos.")


class MockEmbeddingClient(EmbeddingClient):
    """Cliente de embeddings determinista para tests."""

    def __init__(self, dimension: int = 8) -> None:
        self.dimension = dimension

    async def embed(self, textos: list[str]) -> list[list[float]]:
        import hashlib

        resultados: list[list[float]] = []
        for texto in textos:
            semilla = int(hashlib.sha256(texto.encode("utf-8")).hexdigest()[:8], 16)
            rng = np.random.default_rng(semilla)
            vec = rng.random(self.dimension).astype(np.float32)
            vec = vec / np.linalg.norm(vec)
            resultados.append(vec.tolist())
        return resultados


class SentenceTransformerEmbeddingClient(EmbeddingClient):
    """Cliente de embeddings local con sentence-transformers (opcional)."""

    def __init__(self, modelo: str = "all-MiniLM-L6-v2") -> None:
        self.modelo = modelo
        self._model: Any | None = None

    def _cargar_modelo(self) -> Any:
        if self._model is None:
            try:
                from sentence_transformers import SentenceTransformer
            except ImportError as exc:
                raise EmbeddingClientError(
                    "sentence-transformers no está instalado. "
                    "Instálalo con: pip install sentence-transformers"
                ) from exc
            self._model = SentenceTransformer(self.modelo)
        return self._model

    async def embed(self, textos: list[str]) -> list[list[float]]:
        modelo = self._cargar_modelo()
        vectores = modelo.encode(textos, convert_to_numpy=True, show_progress_bar=False)
        return self._normalizar(vectores.tolist())


class OllamaEmbeddingClient(EmbeddingClient):
    """Cliente de embeddings local usando Ollama (/api/embeddings)."""

    def __init__(
        self,
        base_url: str | None = None,
        modelo: str | None = None,
        max_retries: int | None = None,
    ) -> None:
        self.base_url = (
            base_url or os.getenv("OLLAMA_BASE_URL", "http://localhost:11434") or ""
        ).rstrip("/")
        self.modelo = modelo or os.getenv("EMBEDDING_MODEL", "nomic-embed-text")
        self.max_retries = max_retries or int(os.getenv("EMBEDDING_MAX_RETRIES", "3"))
        self._client = httpx.AsyncClient(timeout=60.0)

    async def aclose(self) -> None:
        """Cierra el cliente HTTP subyacente."""
        await self._client.aclose()

    async def embed(self, textos: list[str]) -> list[list[float]]:
        if not self.base_url:
            raise EmbeddingClientError("OLLAMA_BASE_URL no está configurado.")
        vectores: list[list[float]] = []
        for texto in textos:
            payload = {"model": self.modelo, "prompt": texto}
            async for attempt in _retry_policy_embeddings(
                self.max_retries, _es_error_transitorio_httpx
            ):
                with attempt:
                    respuesta = await self._client.post(
                        f"{self.base_url}/api/embeddings",
                        json=payload,
                    )
                    respuesta.raise_for_status()
                    data = respuesta.json()
                    embedding = data.get("embedding")
                    if not embedding:
                        raise EmbeddingClientError(
                            f"Ollama no devolvió embedding para modelo {self.modelo}"
                        )
                    vectores.append(embedding)
                    break
        return self._normalizar(vectores)


def crear_embedding_client(tipo: str | None = None) -> EmbeddingClient:
    """Factoría de clientes de embeddings."""
    tipo = tipo or os.getenv("EMBEDDING_PROVIDER", "api")
    if tipo == "api":
        return APIEmbeddingClient()
    if tipo == "mock":
        return MockEmbeddingClient()
    if tipo == "local":
        return SentenceTransformerEmbeddingClient()
    if tipo == "ollama":
        return OllamaEmbeddingClient()
    raise EmbeddingClientError(f"Proveedor de embeddings desconocido: {tipo}")
