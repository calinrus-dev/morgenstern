"""Tests para el registro de costes no bloqueante de los providers."""

from __future__ import annotations

import asyncio
import threading
from unittest.mock import MagicMock

import pytest

from herramientas.providers.base import LLMClient, RespuestaLLM
from herramientas.providers.mock import MockLLMClient


@pytest.mark.asyncio
async def test_registrar_coste_async_delega_en_hilo() -> None:
    """_registrar_coste_async ejecuta el registro bloqueante fuera del event loop."""
    client = MockLLMClient()
    respuesta = RespuestaLLM("texto", 1, 1, "mock", proveedor="mock")
    hilo_llamada: list[int] = []

    def registrar(resp: RespuestaLLM) -> None:
        hilo_llamada.append(threading.get_ident())

    client._registrar_coste = MagicMock(side_effect=registrar)  # type: ignore[method-assign]

    await client._registrar_coste_async(respuesta)

    client._registrar_coste.assert_called_once_with(respuesta)
    assert hilo_llamada and hilo_llamada[0] != threading.get_ident()


@pytest.mark.asyncio
async def test_registrar_coste_sincrono_sigue_disponible() -> None:
    """La variante síncrona se conserva para callers no async."""
    client = MockLLMClient()
    respuesta = RespuestaLLM("texto", 1, 1, "mock", proveedor="mock")
    # No debe lanzar ni requerir loop.
    LLMClient._registrar_coste(client, respuesta)


@pytest.mark.asyncio
async def test_generate_mock_no_requiere_to_thread() -> None:
    """El cliente mock registra en línea (no-op) y sigue funcionando."""
    client = MockLLMClient(respuesta_fija="hola")
    respuesta = await client.generate("sys", "user")
    assert respuesta.texto == "hola"
    await asyncio.sleep(0)
