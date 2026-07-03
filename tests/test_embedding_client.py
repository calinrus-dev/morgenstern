"""Tests para clientes de embeddings."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock

import httpx
import pytest

from herramientas.services.embedding_client import (
    APIEmbeddingClient,
    EmbeddingClientError,
    MockEmbeddingClient,
    OllamaEmbeddingClient,
    crear_embedding_client,
)


@pytest.mark.asyncio
async def test_mock_embedding_client_normaliza_vectores() -> None:
    cliente = MockEmbeddingClient(dimension=8)
    vectores = await cliente.embed(["hola", "mundo"])
    assert len(vectores) == 2
    assert len(vectores[0]) == 8


@pytest.mark.asyncio
async def test_mock_embedding_client_textos_iguales_mismo_vector() -> None:
    cliente = MockEmbeddingClient(dimension=8)
    v1 = await cliente.embed(["texto"])
    v2 = await cliente.embed(["texto"])
    assert v1 == v2


@pytest.mark.asyncio
async def test_mock_embedding_client_textos_diferentes_diferente_vector() -> None:
    cliente = MockEmbeddingClient(dimension=8)
    v1 = await cliente.embed(["a"])
    v2 = await cliente.embed(["b"])
    assert v1 != v2


def test_crear_embedding_client_mock() -> None:
    cliente = crear_embedding_client("mock")
    assert isinstance(cliente, MockEmbeddingClient)


def test_crear_embedding_client_desconocido() -> None:
    with pytest.raises(EmbeddingClientError):
        crear_embedding_client("desconocido")



@pytest.mark.asyncio
async def test_ollama_embedding_client_embed_normaliza_vectores() -> None:
    cliente = OllamaEmbeddingClient(base_url="http://localhost:11434", modelo="nomic-embed-text")

    class FakeResponse:
        def raise_for_status(self) -> None:
            pass

        def json(self) -> dict[str, Any]:
            return {"embedding": [1.0, 2.0, 3.0]}

    cliente._client.post = AsyncMock(return_value=FakeResponse())  # type: ignore[method-assign]
    vectores = await cliente.embed(["hola", "mundo"])
    assert len(vectores) == 2
    assert len(vectores[0]) == 3
    # Los vectores deben estar normalizados (longitud unitaria).
    assert abs(sum(x * x for x in vectores[0]) - 1.0) < 1e-5


@pytest.mark.asyncio
async def test_ollama_embedding_client_error_sin_embedding() -> None:
    cliente = OllamaEmbeddingClient(base_url="http://localhost:11434")

    class FakeResponse:
        def raise_for_status(self) -> None:
            pass

        def json(self) -> dict[str, Any]:
            return {"embedding": []}

    cliente._client.post = AsyncMock(return_value=FakeResponse())  # type: ignore[method-assign]
    with pytest.raises(EmbeddingClientError):
        await cliente.embed(["hola"])


def test_crear_embedding_client_ollama() -> None:
    cliente = crear_embedding_client("ollama")
    assert isinstance(cliente, OllamaEmbeddingClient)



@pytest.mark.asyncio
async def test_api_embedding_client_reintenta_rate_limit() -> None:
    from openai import RateLimitError

    cliente = APIEmbeddingClient(api_key="fake", modelo="text-embedding-3-small", max_retries=2)

    class FakeEmbedding:
        def __init__(self, embedding: list[float]):
            self.embedding = embedding

    class FakeResponse:
        data = [FakeEmbedding([0.1, 0.2, 0.3])]

    from unittest.mock import MagicMock

    fake_response = MagicMock(request=MagicMock())
    fake_create = AsyncMock(
        side_effect=[
            RateLimitError("rate limit", response=fake_response, body=None),
            FakeResponse(),
        ]
    )

    class FakeEmbeddings:
        create = fake_create

    class FakeClient:
        embeddings = FakeEmbeddings()

    cliente._cliente = FakeClient()

    vectores = await cliente.embed(["hola"])
    assert len(vectores) == 1
    assert fake_create.call_count == 2


@pytest.mark.asyncio
async def test_ollama_embedding_client_reintenta_y_recupera() -> None:
    cliente = OllamaEmbeddingClient(
        base_url="http://localhost:11434", modelo="nomic-embed-text", max_retries=3
    )

    class FakeResponse:
        def raise_for_status(self) -> None:
            pass

        def json(self) -> dict[str, Any]:
            return {"embedding": [1.0, 0.0, 0.0]}

    cliente._client.post = AsyncMock(side_effect=[httpx.ConnectError("fallo"), FakeResponse()])  # type: ignore[method-assign]

    vectores = await cliente.embed(["hola"])
    assert len(vectores) == 1
    assert len(vectores[0]) == 3
    assert cliente._client.post.call_count == 2
