"""Tests para Context Shield."""

from __future__ import annotations

import pytest

from herramientas.providers import MockLLMClient
from herramientas.services import ContextShield
from herramientas.services.context_shield import (
    ContextShieldHaltedError,
    ContextTier,
    _ventana_modelo,
)


def test_ventana_modelo_conocidos() -> None:
    assert _ventana_modelo("gpt-4o") == 128_000
    assert _ventana_modelo("kimi-k1-256k") == 256_000
    assert _ventana_modelo("gemini-1.5-flash") == 1_000_000


def test_ventana_modelo_desconocido_usa_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CONTEXT_TOKEN_BUDGET", raising=False)
    assert _ventana_modelo("modelo-raro") == 128_000


@pytest.mark.asyncio
async def test_no_comprime_si_esta_en_umbral() -> None:
    shield = ContextShield(modelo="mock", max_tokens_modelo=10_000)
    mensajes = [{"role": "user", "content": "hola"}]
    resultado = await shield.proteger_mensajes(mensajes)
    assert resultado == mensajes


@pytest.mark.asyncio
async def test_comprime_mensajes_antiguos() -> None:
    llm = MockLLMClient(respuesta_fija="Resumen compacto.")
    shield = ContextShield(modelo="mock", max_tokens_modelo=100, llm_client=llm, mensajes_retener=1)

    mensajes = [
        {"role": "user", "content": "mensaje antiguo uno " + "x" * 200},
        {"role": "agente", "content": "respuesta antigua uno " + "x" * 200},
        {"role": "user", "content": "mensaje antiguo dos " + "x" * 200},
        {"role": "agente", "content": "respuesta antigua dos " + "x" * 200},
        {"role": "user", "content": "pregunta actual"},
    ]
    resultado = await shield.proteger_mensajes(mensajes)

    # Debe haber un mensaje system con el resumen + los mensajes retenidos.
    assert resultado[0]["role"] == "system"
    assert "Resumen compacto." in resultado[0]["content"]
    assert resultado[-1]["content"] == "pregunta actual"


@pytest.mark.asyncio
async def test_resumen_manual_si_no_hay_llm() -> None:
    shield = ContextShield(modelo="mock", max_tokens_modelo=100, mensajes_retener=1)
    mensajes = [
        {"role": "user", "content": "a" * 800},
        {"role": "user", "content": "pregunta actual"},
    ]
    resultado = await shield.proteger_mensajes(mensajes)
    assert resultado[0]["role"] == "system"
    assert "user:" in resultado[0]["content"].lower()


def test_truncar_texto_largo() -> None:
    shield = ContextShield(modelo="mock", max_tokens_modelo=20)
    texto = "\n".join(f"linea {i}" for i in range(50))
    resultado = shield.proteger_texto(texto)
    assert "truncado" in resultado.lower()
    assert len(resultado) < len(texto)


@pytest.mark.asyncio
async def test_truncar_agresivamente_si_resumen_no_cabe() -> None:
    shield = ContextShield(modelo="mock", max_tokens_modelo=30)
    mensajes = [{"role": "user", "content": "x" * 1000} for _ in range(10)]
    resultado = await shield.proteger_mensajes(mensajes)
    # Debe haber reducido el historial al menos a los mensajes retenidos.
    assert len(resultado) <= shield.mensajes_retener + 1


@pytest.mark.asyncio
async def test_proteger_texto_inmutable_no_trunca() -> None:
    shield = ContextShield(modelo="mock", max_tokens_modelo=10)
    texto = "x" * 500
    resultado = shield.proteger_texto(texto, tier=ContextTier.IMMUTABLE)
    assert resultado == texto


@pytest.mark.asyncio
async def test_proteger_mensajes_por_capas_inmutable_no_se_trunca() -> None:
    shield = ContextShield(modelo="mock", max_tokens_modelo=100)
    mensajes = [
        {"role": "system", "content": "regla esencial", "tier": ContextTier.IMMUTABLE.value},
        {"role": "user", "content": "hola " * 200, "tier": ContextTier.VOLATILE.value},
    ]
    resultado = await shield.proteger_mensajes_por_capas(mensajes)
    assert any("regla esencial" in str(m.get("content", "")) for m in resultado)


@pytest.mark.asyncio
async def test_halt_si_zona_critica_supera_umbral(monkeypatch: pytest.MonkeyPatch) -> None:
    # Forzamos conteo lineal para evitar la compresión de tiktoken en secuencias repetidas.
    monkeypatch.setattr(
        "herramientas.services.context_shield._contar_tokens_texto",
        lambda texto: len(texto),
    )
    shield = ContextShield(modelo="mock", max_tokens_modelo=100)
    # 70 tokens de umbral crítico; inmutable + dinámico deben superarlo.
    mensajes = [
        {"role": "system", "content": "x" * 40, "tier": ContextTier.IMMUTABLE.value},
        {"role": "tool", "content": "y" * 40, "tier": ContextTier.DYNAMIC.value},
    ]
    with pytest.raises(ContextShieldHaltedError):
        await shield.proteger_mensajes_por_capas(mensajes)


@pytest.mark.asyncio
async def test_mensajes_sin_tier_usan_legacy() -> None:
    llm = MockLLMClient(respuesta_fija="Resumen compacto.")
    shield = ContextShield(modelo="mock", max_tokens_modelo=100, llm_client=llm, mensajes_retener=1)
    mensajes = [
        {"role": "user", "content": "a" * 200},
        {"role": "user", "content": "b" * 200},
        {"role": "user", "content": "c" * 200},
        {"role": "user", "content": "d" * 200},
        {"role": "user", "content": "pregunta actual"},
    ]
    resultado = await shield.proteger_mensajes(mensajes)
    assert resultado[0]["role"] == "system"
