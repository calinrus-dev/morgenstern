"""Tests de auditoría — Bug F: el circuit breaker no relee disco por chunk."""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path

import pytest

from herramientas.services import BudgetGuard, StreamingCircuitBreaker


async def _stream(chunks: list[str]) -> AsyncIterator[str]:
    for c in chunks:
        yield c


@pytest.mark.asyncio
async def test_stream_largo_relee_disco_como_mucho_dos_veces(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("LLM_DAILY_BUDGET_LIMIT", "100.0")
    guard = BudgetGuard(ruta_logs=tmp_path)

    lecturas = 0
    original = guard._leer_registro

    def spy() -> dict:
        nonlocal lecturas
        lecturas += 1
        return original()

    monkeypatch.setattr(guard, "_leer_registro", spy)

    cb = StreamingCircuitBreaker(
        "kimi", "kimi-k2.5", tokens_in=1000, budget_guard=guard
    )
    chunks = ["fragmento "] * 500
    async for _ in cb.wrap(_stream(chunks)):
        pass

    assert lecturas <= 2


@pytest.mark.asyncio
async def test_cache_expirada_fuerza_relectura(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("LLM_DAILY_BUDGET_LIMIT", "100.0")
    guard = BudgetGuard(ruta_logs=tmp_path)

    lecturas = 0
    original = guard._leer_registro

    def spy() -> dict:
        nonlocal lecturas
        lecturas += 1
        return original()

    monkeypatch.setattr(guard, "_leer_registro", spy)

    cb = StreamingCircuitBreaker(
        "kimi", "kimi-k2.5", tokens_in=1000, budget_guard=guard, cache_ttl=0.0
    )
    chunks = ["x"] * 10
    async for _ in cb.wrap(_stream(chunks)):
        pass

    # Con TTL 0 cada chunk relee: 1 lectura inicial + 1 por chunk.
    assert lecturas == 1 + len(chunks)


@pytest.mark.asyncio
async def test_breaker_sigue_cortando_con_cache_activa(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """La caché del umbral no impide disparar: el coste se recalcula por chunk."""
    from herramientas.services import StreamingBudgetExceededError

    monkeypatch.setenv("LLM_DAILY_BUDGET_LIMIT", "1.0")
    monkeypatch.setenv("MORGENSTERN_STREAMING_CB_BUDGET_PCT", "0.5")
    guard = BudgetGuard(ruta_logs=tmp_path)
    cb = StreamingCircuitBreaker(
        "kimi", "kimi-k2.5", tokens_in=0, budget_guard=guard, cache_ttl=3600.0
    )
    cb.bytes_por_token = 0.01

    with pytest.raises(StreamingBudgetExceededError):
        async for _ in cb.wrap(_stream(["x"] * 500)):
            pass
