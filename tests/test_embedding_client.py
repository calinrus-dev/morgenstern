"""Tests para clientes de embeddings."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import httpx
import numpy as np
import pytest

from herramientas.services import EmbeddingClientError
from herramientas.services.embedding_client import (
    APIEmbeddingClient,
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


def test_api_embedding_client_init_sin_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("EMBEDDING_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    cliente = APIEmbeddingClient()
    assert cliente.api_key is None


@pytest.mark.asyncio
async def test_api_embedding_client_embed_sin_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("EMBEDDING_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    cliente = APIEmbeddingClient(api_key=None)
    with pytest.raises(EmbeddingClientError, match="No se encontró"):
        await cliente.embed(["hola"])


@pytest.mark.asyncio
async def test_api_embedding_client_embed_normaliza_vectores() -> None:
    fake_embedding = SimpleNamespace(embedding=[0.1, 0.2, 0.3])
    fake_resp = SimpleNamespace(data=[fake_embedding])

    class FakeClient:
        def __init__(self) -> None:
            self.embeddings = SimpleNamespace(create=AsyncMock(return_value=fake_resp))

    cliente = APIEmbeddingClient(api_key="k")
    cliente._cliente = FakeClient()
    vectores = await cliente.embed(["hola"])
    assert len(vectores) == 1
    assert abs(np.linalg.norm(vectores[0]) - 1.0) < 1e-5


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


@pytest.mark.asyncio
async def test_ollama_embedding_client_error_sin_base_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OLLAMA_BASE_URL", "")
    cliente = OllamaEmbeddingClient(base_url="")
    with pytest.raises(EmbeddingClientError, match="OLLAMA_BASE_URL"):
        await cliente.embed(["hola"])


def test_crear_embedding_client_api(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EMBEDDING_PROVIDER", "api")
    monkeypatch.setenv("OPENAI_API_KEY", "k")
    assert isinstance(crear_embedding_client(), APIEmbeddingClient)


def test_crear_embedding_client_ollama() -> None:
    cliente = crear_embedding_client("ollama")
    assert isinstance(cliente, OllamaEmbeddingClient)
