"""Tests de auditoría — Bug E: lock de BudgetGuard y verificación pre-gasto."""

from __future__ import annotations

import threading
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from herramientas.providers import OpenAIClient
from herramientas.services import BudgetExceededError, BudgetGuard


def _guard(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, limite: str | None) -> BudgetGuard:
    if limite is None:
        monkeypatch.delenv("LLM_DAILY_BUDGET_LIMIT", raising=False)
    else:
        monkeypatch.setenv("LLM_DAILY_BUDGET_LIMIT", limite)
    return BudgetGuard(ruta_logs=tmp_path)


def test_registros_concurrentes_no_pierden_llamadas(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    guard = _guard(tmp_path, monkeypatch, limite=None)
    hilos = 4
    llamadas_por_hilo = 5

    def worker() -> None:
        for _ in range(llamadas_por_hilo):
            guard.registrar_llamada("openai", "gpt-4o", 1000, 500)

    threads = [threading.Thread(target=worker) for _ in range(hilos)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    estado = guard.estado_hoy()
    assert estado["llamadas"] == hilos * llamadas_por_hilo
    assert estado["tokens_in"] == hilos * llamadas_por_hilo * 1000
    assert estado["tokens_out"] == hilos * llamadas_por_hilo * 500


def test_registros_concurrentes_entre_instancias_distintas(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Dos instancias (como en procesos distintos) no se pisan el registro."""
    monkeypatch.delenv("LLM_DAILY_BUDGET_LIMIT", raising=False)
    guard_a = BudgetGuard(ruta_logs=tmp_path)
    guard_b = BudgetGuard(ruta_logs=tmp_path)

    def worker(guard: BudgetGuard) -> None:
        for _ in range(5):
            guard.registrar_llamada("openai", "gpt-4o", 100, 100)

    threads = [threading.Thread(target=worker, args=(g,)) for g in (guard_a, guard_b)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    estado = BudgetGuard(ruta_logs=tmp_path).estado_hoy()
    assert estado["llamadas"] == 10


@pytest.mark.asyncio
async def test_generate_rechaza_antes_de_llamar_api_si_limite_agotado(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    guard = _guard(tmp_path, monkeypatch, limite="0.0001")
    # Agota el presupuesto: registrar_llamada persiste y lanza post-gasto.
    with pytest.raises(BudgetExceededError):
        guard.registrar_llamada("openai", "gpt-4o", 1_000_000, 1_000_000)

    client = OpenAIClient(api_key="fake")
    client._budget_guard = guard
    client._client = MagicMock()
    client._client.chat.completions.create = AsyncMock()

    with pytest.raises(BudgetExceededError):
        await client.generate("system", "user")

    client._client.chat.completions.create.assert_not_called()


@pytest.mark.asyncio
async def test_generate_stream_rechaza_antes_de_llamar_api_si_limite_agotado(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    guard = _guard(tmp_path, monkeypatch, limite="0.0001")
    with pytest.raises(BudgetExceededError):
        guard.registrar_llamada("openai", "gpt-4o", 1_000_000, 1_000_000)

    client = OpenAIClient(api_key="fake")
    client._budget_guard = guard
    client._client = MagicMock()
    client._client.chat.completions.create = AsyncMock()

    with pytest.raises(BudgetExceededError):
        [t async for t in client.generate_stream("system", "user")]

    client._client.chat.completions.create.assert_not_called()


@pytest.mark.asyncio
async def test_sin_limite_configurado_no_hay_rechazo_previo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    guard = _guard(tmp_path, monkeypatch, limite=None)
    guard.registrar_llamada("openai", "gpt-4o", 10_000_000, 10_000_000)

    client = OpenAIClient(api_key="fake")
    client._budget_guard = guard
    respuesta_fake = MagicMock()
    respuesta_fake.choices = [MagicMock()]
    respuesta_fake.choices[0].message.content = "ok"
    respuesta_fake.choices[0].message.reasoning_content = None
    respuesta_fake.choices[0].message.tool_calls = None
    respuesta_fake.usage = MagicMock(prompt_tokens=1, completion_tokens=1)
    client._client = MagicMock()
    client._client.chat.completions.create = AsyncMock(return_value=respuesta_fake)

    respuesta = await client.generate("system", "user")

    assert respuesta.texto == "ok"
    client._client.chat.completions.create.assert_awaited_once()
