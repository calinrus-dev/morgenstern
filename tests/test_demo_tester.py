"""Tests para el servicio de prueba integrado demo_tester."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from herramientas.services.demo_tester import ejecutar_demo_completo


@pytest.mark.asyncio
async def test_ejecutar_demo_completo_mock() -> None:
    """Verifica que el flujo completo de prueba se ejecute y limpie correctamente usando mocks."""
    # Mock LLM Client
    mock_client = MagicMock()
    mock_client.proveedor = "mock"
    mock_client.model = "mock-model"

    class FakeRes:
        texto = "—Hola —dijo ella."
        tokens_entrada = 10
        tokens_salida = 5

    mock_client.generate = AsyncMock(return_value=FakeRes())
    mock_client.aclose = AsyncMock()

    # Mock DeliveryPipeline
    mock_pipeline = MagicMock()
    mock_pipeline.exportar = AsyncMock(
        return_value={
            "ok": True,
            "epub": {"ruta": "fake.epub"},
            "audio": {"rutas": ["fake.wav"]},
        }
    )

    logs: list[str] = []

    def log_fn(msg: str) -> None:
        logs.append(msg)

    with (
        patch("herramientas.services.demo_tester.crear_cliente_llm", return_value=mock_client),
        patch("herramientas.services.demo_tester.DeliveryPipeline", return_value=mock_pipeline),
    ):
        exito, mensaje = await ejecutar_demo_completo(on_log_fn=log_fn)

    assert exito is True
    assert "Integración" in mensaje or "integración" in mensaje or "Integracion" in mensaje
    assert any("FASE 1" in linea for linea in logs)
    assert any("FASE 2" in linea for linea in logs)
    assert any("FASE 3" in linea for linea in logs)
    assert any("FASE 4" in linea for linea in logs)
    assert any("FASE 5" in linea for linea in logs)
