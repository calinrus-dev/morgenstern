"""Tests para OllamaClient."""

from typing import Any
from unittest.mock import AsyncMock

import httpx
import pytest

from herramientas.providers import OllamaClient


@pytest.mark.asyncio
async def test_ollama_client_generate() -> None:
    cliente = OllamaClient(base_url="http://test", model="test-model")

    async def fake_post(url, json):
        class FakeResponse:
            def raise_for_status(self): ...
            def json(self):
                return {"message": {"content": "respuesta local"}}

        return FakeResponse()

    cliente._client.post = AsyncMock(side_effect=fake_post)
    resp = await cliente.generate("system", "user")
    assert resp.texto == "respuesta local"
    assert resp.proveedor == "ollama"


@pytest.mark.asyncio
async def test_ollama_client_reintenta_y_recupera() -> None:
    cliente = OllamaClient(base_url="http://test", model="test-model", max_retries=3)

    class FakeResponse:
        def raise_for_status(self) -> None:
            pass

        def json(self) -> dict[str, Any]:
            return {"message": {"content": "respuesta tras reintentos"}}

    fallos = [httpx.ConnectError("fallo 1"), httpx.ConnectError("fallo 2")]
    cliente._client.post = AsyncMock(side_effect=[*fallos, FakeResponse()])

    respuesta = await cliente.generate("system", "user")
    assert respuesta.texto == "respuesta tras reintentos"
    assert cliente._client.post.call_count == 3


@pytest.mark.asyncio
async def test_ollama_client_agota_reintentos() -> None:
    cliente = OllamaClient(base_url="http://test", model="test-model", max_retries=2)
    cliente._client.post = AsyncMock(side_effect=httpx.ConnectError("siempre falla"))

    with pytest.raises(httpx.ConnectError):
        await cliente.generate("system", "user")
    assert cliente._client.post.call_count == 2
