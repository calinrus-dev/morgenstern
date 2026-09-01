"""Tests para el autopilot conversacional y el planificador."""

from __future__ import annotations

from typing import Any

import pytest

from herramientas.services import AutopilotPlanner, AutopilotPlannerMock


class FakeLLMClient:
    def __init__(self, respuesta: str) -> None:
        self.respuesta = respuesta

    async def generate(self, system_prompt: str, user_prompt: str) -> Any:
        class Resp:
            pass

        r = Resp()
        r.texto = self.respuesta
        r.tokens_entrada = 10
        r.tokens_salida = 20
        return r


@pytest.fixture
def planner(tmp_path, monkeypatch):
    from herramientas import paths as paths_mod

    monkeypatch.setattr(paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
    (tmp_path / "proyectos" / "demo" / "arcos" / "acto_1" / "capitulos" / "01").mkdir(parents=True)
    return AutopilotPlanner("demo")


@pytest.mark.asyncio
async def test_planificar_sin_llm_devuelve_caps_sin_texto(planner, tmp_path):
    resultado = await planner.planificar("rellenar capítulos vacíos")
    assert len(resultado) == 1
    assert resultado[0]["arco"] == "acto_1"
    assert resultado[0]["capitulo"] == "01"


@pytest.mark.asyncio
async def test_planificar_parsea_json_llm(tmp_path, monkeypatch):
    from herramientas import paths as paths_mod

    monkeypatch.setattr(paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
    (tmp_path / "proyectos" / "demo").mkdir(parents=True)
    respuesta = '{"tareas": [{"arco": "acto_1", "capitulo": "02", "descripcion": "x"}]}'
    planner = AutopilotPlanner("demo", llm_client=FakeLLMClient(respuesta))
    resultado = await planner.planificar("escribir capítulo 2")
    assert len(resultado) == 1
    assert resultado[0]["capitulo"] == "02"


@pytest.mark.asyncio
async def test_planificar_json_en_bloque_markdown(tmp_path, monkeypatch):
    from herramientas import paths as paths_mod

    monkeypatch.setattr(paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
    (tmp_path / "proyectos" / "demo").mkdir(parents=True)
    respuesta = '```json\n{"tareas": [{"arco": "a", "capitulo": "c", "descripcion": "d"}]}\n```'
    planner = AutopilotPlanner("demo", llm_client=FakeLLMClient(respuesta))
    resultado = await planner.planificar("x")
    assert resultado[0]["arco"] == "a"


def test_autopilot_planner_mock():
    mock = AutopilotPlannerMock("demo", tareas=[{"arco": "a", "capitulo": "c"}])
    assert mock.llm_client is not None
