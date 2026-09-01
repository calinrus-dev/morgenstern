"""Tests de auditoría: esquema canónico de mensajes en AgentLoop."""

from __future__ import annotations

from pathlib import Path

import pytest

from herramientas import paths as paths_mod
from herramientas.providers import MockLLMClient
from herramientas.services import AgentLoop, TaskRegistry, ToolRegistry
from herramientas.services.agent_loop import _normalizar_mensaje


@pytest.fixture
def registry(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ToolRegistry:
    monkeypatch.setattr(paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
    proyecto = "test_ip"
    (paths_mod.ruta_proyecto(proyecto) / "arcos" / "acto_1" / "capitulos" / "01").mkdir(
        parents=True
    )
    return ToolRegistry(proyecto=proyecto, task_registry=TaskRegistry())


def test_normalizar_mensaje_legacy() -> None:
    assert _normalizar_mensaje({"rol": "user", "mensaje": "hola"}) == {
        "role": "user",
        "content": "hola",
    }


def test_normalizar_mensaje_canonico_no_se_altera() -> None:
    mensaje = {"role": "assistant", "content": "ok", "tool_calls": []}
    assert _normalizar_mensaje(mensaje) == mensaje


def test_normalizar_mensaje_prioriza_canonico() -> None:
    """Si coexisten ambos esquemas, gana ``role``/``content``."""
    assert _normalizar_mensaje(
        {"role": "user", "content": "nuevo", "rol": "system", "mensaje": "viejo"}
    ) == {"role": "user", "content": "nuevo"}


def test_construir_historial_normaliza_legacy(registry: ToolRegistry) -> None:
    loop = AgentLoop(
        llm_client=MockLLMClient(respuesta_fija="ok"),
        system_prompt="Eres un asistente.",
        tool_registry=registry,
    )
    historial = loop._construir_historial(
        "Hola",
        [],
        [{"rol": "user", "mensaje": "previo"}, {"role": "assistant", "content": "resp"}],
    )
    assert historial[1] == {"role": "user", "content": "previo"}
    assert historial[2] == {"role": "assistant", "content": "resp"}
    for mensaje in historial:
        assert "rol" not in mensaje
        assert "mensaje" not in mensaje


def test_ultimo_texto_asistente_tolerante() -> None:
    historial = [{"rol": "assistant", "mensaje": "respuesta legacy"}]
    assert AgentLoop._ultimo_texto_asistente(historial) == "respuesta legacy"


@pytest.mark.asyncio
async def test_run_con_historial_legacy(registry: ToolRegistry) -> None:
    loop = AgentLoop(
        llm_client=MockLLMClient(respuesta_fija="Respuesta final."),
        system_prompt="Eres un asistente.",
        tool_registry=registry,
        max_steps=2,
    )
    resultado = await loop.run(
        "Hola",
        history=[{"rol": "user", "mensaje": "contexto previo"}],
    )
    assert resultado.texto == "Respuesta final."
    assert {"role": "user", "content": "contexto previo"} in resultado.historial
