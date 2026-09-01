"""Tests del rate limiter."""

from __future__ import annotations

import asyncio

import pytest

from herramientas.services import RateLimiter


@pytest.fixture(autouse=True)
def reset_limiter(monkeypatch):
    RateLimiter.reset()
    yield
    RateLimiter.reset()


@pytest.mark.asyncio
async def test_limiter_inactive_when_no_config(monkeypatch):
    monkeypatch.delenv("LLM_MAX_RPM", raising=False)
    monkeypatch.delenv("LLM_MAX_TPM", raising=False)
    limiter = RateLimiter()
    start = asyncio.get_event_loop().time()
    await limiter.acquire(tokens_in=100000)
    assert asyncio.get_event_loop().time() - start < 0.1


@pytest.mark.asyncio
async def test_limiter_respects_rpm(monkeypatch):
    monkeypatch.setenv("LLM_MAX_RPM", "2")
    monkeypatch.delenv("LLM_MAX_TPM", raising=False)
    limiter = RateLimiter()
    await limiter.acquire()  # consume 1
    start = asyncio.get_event_loop().time()
    await limiter.acquire()  # consume 2
    assert asyncio.get_event_loop().time() - start < 0.1
    # Tercera request debe esperar ~30s; no esperamos tanto, verificamos que retrasa.
    task = asyncio.create_task(limiter.acquire())
    await asyncio.sleep(0.05)
    assert not task.done()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task


@pytest.mark.asyncio
async def test_limiter_respects_tpm(monkeypatch):
    monkeypatch.delenv("LLM_MAX_RPM", raising=False)
    monkeypatch.setenv("LLM_MAX_TPM", "10")
    limiter = RateLimiter()
    await limiter.acquire(tokens_in=10)
    task = asyncio.create_task(limiter.acquire(tokens_in=1))
    await asyncio.sleep(0.05)
    assert not task.done()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task


@pytest.mark.asyncio
async def test_record_output_reduces_bucket(monkeypatch):
    monkeypatch.delenv("LLM_MAX_RPM", raising=False)
    monkeypatch.setenv("LLM_MAX_TPM", "20")
    limiter = RateLimiter()
    await limiter.acquire(tokens_in=5)
    limiter.record_output(tokens_out=10)
    # Quedan 5 tokens disponibles en el bucket (sin refill).
    await limiter.acquire(tokens_in=5)
    task = asyncio.create_task(limiter.acquire(tokens_in=1))
    await asyncio.sleep(0.05)
    assert not task.done()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
