"""Tests para Context Shield."""

from __future__ import annotations

import pytest

from herramientas.api_client import MockLLMClient
from herramientas.services.context_shield import ContextShield, _ventana_modelo


def test_ventana_modelo_conocidos() -> None:
    assert _ventana_modelo("gpt-4o") == 128_000
    assert _ventana_modelo("kimi-k1-256k") == 256_000
    assert _ventana_modelo("gemini-1.5-flash") == 1_000_000


def test_ventana_modelo_desconocido_usa_default() -> None:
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
    shield = ContextShield(
        modelo="mock", max_tokens_modelo=100, llm_client=llm, mensajes_retener=1
    )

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
