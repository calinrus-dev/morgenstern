"""Tests de auditoría — Bug B: sin duplicación al conmutar a fallback en streaming."""

from __future__ import annotations

from typing import Any

import httpx
import pytest

from herramientas.providers import CompositeLLMClient, MockLLMClient


class _StreamParcial(MockLLMClient):
    """Primario que emite N chunks y luego falla con un error recuperable."""

    def __init__(self, chunks: list[str], exc: Exception) -> None:
        super().__init__()
        self._chunks = chunks
        self._exc = exc

    async def generate_stream(self, system_prompt: str, user_prompt: str) -> Any:
        for chunk in self._chunks:
            yield chunk
        raise self._exc


class _FallbackEspia(MockLLMClient):
    """Fallback que registra si su stream fue invocado."""

    def __init__(self) -> None:
        super().__init__(respuesta_fija="fallback completo")
        self.stream_invocado = False

    async def generate_stream(self, system_prompt: str, user_prompt: str) -> Any:
        self.stream_invocado = True
        async for token in super().generate_stream(system_prompt, user_prompt):
            yield token


@pytest.mark.asyncio
async def test_fallo_antes_del_primer_chunk_usa_fallback() -> None:
    primario = _StreamParcial([], httpx.ConnectError("primary down"))
    fallback = _FallbackEspia()
    composite = CompositeLLMClient(primario=primario, fallback=fallback)

    tokens = [t async for t in composite.generate_stream("system", "user")]

    assert fallback.stream_invocado
    assert "fallback" in "".join(tokens)


@pytest.mark.asyncio
async def test_fallo_tras_chunks_emitidos_no_duplica_ni_usa_fallback() -> None:
    primario = _StreamParcial(["alpha ", "beta "], httpx.ConnectError("mid-stream down"))
    fallback = _FallbackEspia()
    composite = CompositeLLMClient(primario=primario, fallback=fallback)

    tokens: list[str] = []
    with pytest.raises(httpx.ConnectError):
        async for token in composite.generate_stream("system", "user"):
            tokens.append(token)

    # Solo lo emitido por el primario; sin regeneración concatenada del fallback.
    assert tokens == ["alpha ", "beta "]
    assert not fallback.stream_invocado


@pytest.mark.asyncio
async def test_fallo_no_recuperable_tras_chunks_propaga_sin_fallback() -> None:
    primario = _StreamParcial(["alpha "], ValueError("fallo de validación"))
    fallback = _FallbackEspia()
    composite = CompositeLLMClient(primario=primario, fallback=fallback)

    tokens: list[str] = []
    with pytest.raises(ValueError, match="fallo de validación"):
        async for token in composite.generate_stream("system", "user"):
            tokens.append(token)

    assert tokens == ["alpha "]
    assert not fallback.stream_invocado
