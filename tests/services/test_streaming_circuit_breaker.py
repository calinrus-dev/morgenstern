"""Tests para StreamingCircuitBreaker."""

from __future__ import annotations

import pytest

from herramientas.services import StreamingBudgetExceededError, StreamingCircuitBreaker


class FakeBudgetGuard:
    def __init__(self, limite: float | None, gastado: float = 0.0) -> None:
        self._limite = limite
        self._gastado = gastado

    def estado_hoy(self):
        return {
            "limite_usd": self._limite,
            "gastado_usd": self._gastado,
        }


async def _stream(chunks: list[str]):
    for c in chunks:
        yield c


@pytest.mark.asyncio
async def test_wrap_emite_todos_los_chunks_sin_disparar():
    guard = FakeBudgetGuard(limite=100.0, gastado=0.0)
    cb = StreamingCircuitBreaker("kimi", "kimi-k2.5", tokens_in=1000, budget_guard=guard)
    out = []
    async for chunk in cb.wrap(_stream(["hola ", "mundo"])):
        out.append(chunk)
    assert out == ["hola ", "mundo"]
    assert cb.tokens_out_estimados > 0


@pytest.mark.asyncio
async def test_corta_cuando_supera_umbral(monkeypatch):
    monkeypatch.setenv("MORGENSTERN_STREAMING_CB_BUDGET_PCT", "0.5")
    # tarifa kimik2.5 out = 10$/1M -> 1 token = 0.00001 USD
    # umbral = 0.5 USD; necesitamos 50000 tokens estimados de salida
    guard = FakeBudgetGuard(limite=1.0, gastado=0.0)
    cb = StreamingCircuitBreaker("kimi", "kimi-k2.5", tokens_in=0, budget_guard=guard)
    # cada chunk "x" es 1 byte -> 0.25 token -> 0.0000025 USD
    # disparará tras ~200k bytes; forzamos bytes_por_token bajo
    cb.bytes_por_token = 0.01
    chunks = ["x"] * 500

    with pytest.raises(StreamingBudgetExceededError):
        async for _ in cb.wrap(_stream(chunks)):
            pass


@pytest.mark.asyncio
async def test_disabled_no_dispara(monkeypatch):
    monkeypatch.setenv("MORGENSTERN_STREAMING_CB_ENABLED", "false")
    guard = FakeBudgetGuard(limite=0.01, gastado=0.0)
    cb = StreamingCircuitBreaker("kimi", "kimi-k2.5", tokens_in=0, budget_guard=guard)
    cb.bytes_por_token = 0.01
    out = []
    async for chunk in cb.wrap(_stream(["x"] * 500)):
        out.append(chunk)
    assert len(out) == 500
