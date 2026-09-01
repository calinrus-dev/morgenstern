"""Tests de auditoría — Bug A: usage real en streaming y stream_options."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from herramientas.providers import OpenAIClient, RespuestaLLM


def _chunk(texto: str | None = None, usage: Any = None) -> MagicMock:
    """Crea un chunk de streaming simulado; ``texto=None`` produce choices vacío."""
    chunk = MagicMock()
    if texto is None:
        chunk.choices = []
    else:
        delta = MagicMock()
        delta.content = texto
        choice = MagicMock()
        choice.delta = delta
        chunk.choices = [choice]
    chunk.usage = usage
    return chunk


@pytest.mark.asyncio
async def test_stream_usa_tokens_reales_del_chunk_final_de_usage() -> None:
    client = OpenAIClient(api_key="fake")
    usage = MagicMock(prompt_tokens=123, completion_tokens=45)

    async def fake_response() -> Any:
        yield _chunk("hola")
        yield _chunk(" mundo")
        yield _chunk(None, usage=usage)  # chunk final solo con usage

    client._client = MagicMock()
    client._client.chat.completions.create = AsyncMock(return_value=fake_response())
    registrar = MagicMock()
    client._registrar_coste = registrar

    tokens = [t async for t in client.generate_stream("system", "user prompt")]

    assert "".join(tokens) == "hola mundo"
    respuesta = registrar.call_args[0][0]
    assert isinstance(respuesta, RespuestaLLM)
    assert respuesta.tokens_entrada == 123
    assert respuesta.tokens_salida == 45


@pytest.mark.asyncio
async def test_stream_pide_include_usage_en_stream_options() -> None:
    client = OpenAIClient(api_key="fake")

    async def fake_response() -> Any:
        yield _chunk("ok")

    client._client = MagicMock()
    client._client.chat.completions.create = AsyncMock(return_value=fake_response())
    client._registrar_coste = MagicMock()

    [t async for t in client.generate_stream("system", "user")]

    kwargs = client._client.chat.completions.create.call_args.kwargs
    assert kwargs["stream"] is True
    assert kwargs["stream_options"] == {"include_usage": True}


@pytest.mark.asyncio
async def test_stream_sin_usa_estima_tokens_por_bytes() -> None:
    client = OpenAIClient(api_key="fake")

    async def fake_response() -> Any:
        yield _chunk("abcd")  # 4 bytes -> 1 token estimado
        yield _chunk(None, usage=None)  # chunk final sin usage

    client._client = MagicMock()
    client._client.chat.completions.create = AsyncMock(return_value=fake_response())
    registrar = MagicMock()
    client._registrar_coste = registrar

    tokens = [t async for t in client.generate_stream("sys", "user")]

    assert "".join(tokens) == "abcd"
    respuesta = registrar.call_args[0][0]
    estimado_in = (len(b"sys") + len(b"user")) // 4
    assert respuesta.tokens_entrada == estimado_in
    assert respuesta.tokens_salida == max(1, len(b"abcd") // 4)


@pytest.mark.asyncio
async def test_stream_provider_legacy_sin_stream_options_reintenta_sin_el() -> None:
    client = OpenAIClient(api_key="fake")

    async def fake_response() -> Any:
        yield _chunk("ok")

    create = AsyncMock(
        side_effect=[
            Exception("Unrecognized request argument: stream_options"),
            fake_response(),
        ]
    )
    client._client = MagicMock()
    client._client.chat.completions.create = create
    client._registrar_coste = MagicMock()

    tokens = [t async for t in client.generate_stream("system", "user")]

    assert tokens == ["ok"]
    assert create.call_count == 2
    assert "stream_options" in create.call_args_list[0].kwargs
    assert "stream_options" not in create.call_args_list[1].kwargs


@pytest.mark.asyncio
async def test_stream_error_no_relacionado_con_stream_options_propaga() -> None:
    client = OpenAIClient(api_key="fake")

    create = AsyncMock(side_effect=ValueError("otro error de validación"))
    client._client = MagicMock()
    client._client.chat.completions.create = create

    with pytest.raises(ValueError, match="otro error"):
        [t async for t in client.generate_stream("system", "user")]
    assert create.call_count == 1
