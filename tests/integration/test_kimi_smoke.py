"""Test de humo opt-in para la API de Kimi (Moonshot AI).

Ejecutar solo con:
    RUN_INTEGRATION_TESTS=1 KIMI_API_KEY=sk-... pytest tests/integration/test_kimi_smoke.py
"""

from __future__ import annotations

import os

import pytest

from herramientas.api_client import KimiClient


@pytest.mark.asyncio
@pytest.mark.skipif(
    not os.getenv("RUN_INTEGRATION_TESTS"), reason="requiere RUN_INTEGRATION_TESTS=1"
)
async def test_kimi_respuesta_minima() -> None:
    api_key = os.getenv("KIMI_API_KEY")
    if not api_key:
        pytest.skip("KIMI_API_KEY no configurada")

    cliente = KimiClient(
        api_key=api_key,
        model="kimi-k2.5",
        max_tokens=50,
        timeout=60.0,
    )
    respuesta = await cliente.generate(
        system_prompt="Eres un asistente conciso.",
        user_prompt="Responde únicamente con la palabra 'pong'.",
    )
    assert respuesta.proveedor == "kimi"
    assert isinstance(respuesta.texto, str)
    assert len(respuesta.texto.strip()) > 0
    assert respuesta.tokens_salida >= 0
