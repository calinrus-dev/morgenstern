"""Tests del compactador de memoria de chat."""

from __future__ import annotations

from pathlib import Path

import pytest

from herramientas import paths as paths_mod
from herramientas.providers import LLMClient, RespuestaLLM
from herramientas.services import MemoryCompactor


class MockLLM(LLMClient):
    def __init__(self, respuesta: str = "Resumen generado."):
        self.respuesta = respuesta

    async def generate(self, system_prompt: str, user_prompt: str) -> RespuestaLLM:
        return RespuestaLLM(
            texto=self.respuesta,
            tokens_entrada=10,
            tokens_salida=5,
            modelo="mock",
        )


@pytest.fixture
def tmp_proyecto(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
    proyecto = "test_ip"
    (paths_mod.ruta_proyecto(proyecto) / "arcos" / "acto_1" / "capitulos" / "01").mkdir(
        parents=True
    )
    return proyecto


def test_no_necesita_compactar():
    compactor = MemoryCompactor(threshold_tokens=1000)
    historial = [{"rol": "user", "mensaje": "Hola"}]
    assert not compactor.necesita_compactar(historial)


def test_necesita_compactar():
    compactor = MemoryCompactor(threshold_tokens=10)
    historial = [{"rol": "user", "mensaje": "a" * 100}]
    assert compactor.necesita_compactar(historial)


@pytest.mark.asyncio
async def test_compactar_devuelve_resumen(tmp_proyecto):
    compactor = MemoryCompactor(llm_client=MockLLM("Resumen de prueba"))
    historial = [
        {"rol": "user", "mensaje": "Mensaje 1"},
        {"rol": "agente", "mensaje": "Respuesta 1"},
        {"rol": "user", "mensaje": "Mensaje 2"},
        {"rol": "agente", "mensaje": "Respuesta 2"},
        {"rol": "user", "mensaje": "Mensaje 3"},
        {"rol": "agente", "mensaje": "Respuesta 3"},
    ]
    resultado = await compactor.compactar(
        historial,
        proyecto=tmp_proyecto,
        arco="acto_1",
        capitulo="01",
        sesion="default",
    )
    assert "Resumen de prueba" in resultado.resumen
    assert resultado.mensajes_resumidos == 2  # total 6 - 4 contexto
    assert resultado.ruta_resumen is not None
    assert resultado.ruta_resumen.exists()


@pytest.mark.asyncio
async def test_compactar_modifica_historial(tmp_proyecto):
    compactor = MemoryCompactor(llm_client=MockLLM("Resumen"), mensajes_contexto=1)
    historial = [
        {"rol": "user", "mensaje": "Antiguo"},
        {"rol": "user", "mensaje": "Reciente"},
    ]
    await compactor.compactar(
        historial,
        proyecto=tmp_proyecto,
        arco="acto_1",
        capitulo="01",
        sesion="default",
    )
    assert len(historial) == 2
    assert historial[0]["role"] == "system"
    assert "Resumen" in historial[0]["content"]
    assert historial[1]["mensaje"] == "Reciente"


@pytest.mark.asyncio
async def test_compactar_sin_llm(tmp_proyecto):
    compactor = MemoryCompactor()
    historial = [
        {"rol": "user", "mensaje": "Mensaje 1"},
        {"rol": "agente", "mensaje": "Respuesta 1"},
        {"rol": "user", "mensaje": "Mensaje 2"},
        {"rol": "agente", "mensaje": "Respuesta 2"},
        {"rol": "user", "mensaje": "Mensaje 3"},
        {"rol": "agente", "mensaje": "Respuesta 3"},
    ]
    resultado = await compactor.compactar(
        historial,
        proyecto=tmp_proyecto,
        arco="acto_1",
        capitulo="01",
        sesion="default",
    )
    assert resultado.mensajes_resumidos == 2
    assert "user:" in resultado.resumen
