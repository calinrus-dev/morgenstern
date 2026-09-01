"""Tests del bucle multi-step del agente."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from herramientas import paths as paths_mod
from herramientas.providers import LLMClient, MockLLMClient, RespuestaLLM
from herramientas.services import AgentLoop, TaskRegistry, ToolRegistry


class MockLLM(LLMClient):
    """Cliente LLM programable para tests."""

    def __init__(
        self,
        respuestas: list[str] | None = None,
        tool_calls_por_paso: list[list[dict[str, Any]]] | None = None,
    ):
        self.respuestas = list(respuestas or ["Respuesta directa."])
        self.tool_calls_por_paso = tool_calls_por_paso or []
        self._index = 0

    async def generate(self, system_prompt: str, user_prompt: str) -> RespuestaLLM:
        texto = self.respuestas[self._index % len(self.respuestas)]
        self._index += 1
        return RespuestaLLM(
            texto=texto,
            tokens_entrada=len(user_prompt.encode("utf-8")) // 4,
            tokens_salida=len(texto.encode("utf-8")) // 4,
            modelo="mock",
            proveedor="mock",
        )

    async def llamar_llm_nativo(
        self,
        mensajes: list[dict[str, Any]],
        esquema_tools: list[dict[str, Any]] | None = None,
    ) -> RespuestaLLM:
        idx = self._index % len(self.respuestas)
        texto = self.respuestas[idx]
        tool_calls = self.tool_calls_por_paso[idx] if idx < len(self.tool_calls_por_paso) else []
        self._index += 1
        return RespuestaLLM(
            texto=texto,
            tokens_entrada=(
                sum(len(str(m.get("content", "")).encode("utf-8")) for m in mensajes) // 4
            ),
            tokens_salida=len(texto.encode("utf-8")) // 4,
            modelo="mock",
            proveedor="mock",
            tool_calls=list(tool_calls),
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


@pytest.fixture
def registry(tmp_proyecto):
    return ToolRegistry(proyecto=tmp_proyecto, task_registry=TaskRegistry())


@pytest.mark.asyncio
async def test_run_respuesta_directa(registry):
    loop = AgentLoop(
        llm_client=MockLLM(["Hola, usuario."]),
        system_prompt="Eres un asistente.",
        tool_registry=registry,
        max_steps=3,
    )
    resultado = await loop.run("Hola")
    assert resultado.texto == "Hola, usuario."
    assert resultado.pasos == 1


@pytest.mark.asyncio
async def test_run_streaming_emite_tokens(registry):
    tokens: list[tuple[str, str]] = []

    async def on_token(content: str, thinking: str) -> None:
        tokens.append((content, thinking))

    loop = AgentLoop(
        llm_client=MockLLM(["Hola, usuario."]),
        system_prompt="Eres un asistente.",
        tool_registry=registry,
        max_steps=3,
    )
    resultado = await loop.run("Hola", on_token=on_token)
    assert resultado.texto == "Hola, usuario."
    assert len(tokens) > 0
    assert tokens[-1][0] == "Hola, usuario."


@pytest.mark.asyncio
async def test_run_captura_pensamiento(registry):
    class MockLLMConPensamiento(LLMClient):
        async def generate(self, system_prompt: str, user_prompt: str) -> RespuestaLLM:
            return RespuestaLLM(
                texto="Respuesta final.",
                tokens_entrada=4,
                tokens_salida=4,
                modelo="mock",
                proveedor="mock",
                pensamiento="Pensamiento interno del modelo.",
            )

        async def llamar_llm_nativo(
            self,
            mensajes: list[dict[str, Any]],
            esquema_tools: list[dict[str, Any]] | None = None,
        ) -> RespuestaLLM:
            return await self.generate("", "")

    loop = AgentLoop(
        llm_client=MockLLMConPensamiento(),
        system_prompt="Eres un asistente.",
        tool_registry=registry,
        max_steps=3,
    )
    resultado = await loop.run("Hola")
    assert resultado.texto == "Respuesta final."
    assert resultado.pensamientos == ["Pensamiento interno del modelo."]


@pytest.mark.asyncio
async def test_run_tool_call_leer_archivo(registry, tmp_proyecto):
    ruta_proyecto = paths_mod.ruta_proyecto(tmp_proyecto)
    (ruta_proyecto / "notas.md").write_text("Contenido secreto", encoding="utf-8")

    llamada = json.dumps({"nombre": "read", "argumentos": {"ruta": "notas.md"}}, ensure_ascii=False)
    loop = AgentLoop(
        llm_client=MockLLM(
            [
                f"TOOL:{llamada}",
                "Aquí tienes el contenido.",
            ]
        ),
        system_prompt="Eres un asistente.",
        tool_registry=registry,
        max_steps=3,
    )
    resultado = await loop.run("Lee notas.md")
    assert resultado.texto == "Aquí tienes el contenido."
    assert resultado.pasos == 2
    assert any(
        p.get("role") == "assistant" and "TOOL:" in str(p.get("content", ""))
        for p in resultado.historial
    )


@pytest.mark.asyncio
async def test_run_native_tool_call(registry, tmp_proyecto):
    """
    Valida que el Tool Calling nativo incluye el mensaje assistant con
    tool_calls antes del mensaje role: "tool".
    """
    ruta_proyecto = paths_mod.ruta_proyecto(tmp_proyecto)
    (ruta_proyecto / "notas.md").write_text("Contenido nativo", encoding="utf-8")

    tool_calls = [
        {
            "id": "call_1",
            "function": {
                "name": "read",
                "arguments": json.dumps({"ruta": "notas.md"}),
            },
        }
    ]
    loop = AgentLoop(
        llm_client=MockLLM(
            respuestas=["", "Aquí tienes el contenido leído."],
            tool_calls_por_paso=[tool_calls],
        ),
        system_prompt="Eres un asistente.",
        tool_registry=registry,
        max_steps=3,
    )
    resultado = await loop.run("Lee notas.md")

    assert resultado.texto == "Aquí tienes el contenido leído."
    assert resultado.pasos == 2

    # Verificar secuencia exigida por OpenAI/Anthropic/Gemini.
    roles = [m.get("role") for m in resultado.historial]
    assert "assistant" in roles
    assert "tool" in roles
    idx_assistant = roles.index("assistant")
    idx_tool = roles.index("tool")
    assert idx_assistant < idx_tool

    assistant_msg = resultado.historial[idx_assistant]
    assert "tool_calls" in assistant_msg
    assert assistant_msg["tool_calls"][0]["function"]["name"] == "read"


@pytest.mark.asyncio
async def test_run_tool_desconocida(registry):
    llamada = json.dumps({"nombre": "no_existe", "argumentos": {}}, ensure_ascii=False)
    loop = AgentLoop(
        llm_client=MockLLM(
            [
                f"TOOL:{llamada}",
                "No pude usar esa herramienta.",
            ]
        ),
        system_prompt="Eres un asistente.",
        tool_registry=registry,
        max_steps=3,
    )
    resultado = await loop.run("Prueba")
    assert resultado.texto == "No pude usar esa herramienta."


@pytest.mark.asyncio
async def test_run_max_steps(registry):
    llamada = json.dumps(
        {"nombre": "read", "argumentos": {"ruta": "inexistente.md"}},
        ensure_ascii=False,
    )
    loop = AgentLoop(
        llm_client=MockLLM([f"TOOL:{llamada}"]),
        system_prompt="Eres un asistente.",
        tool_registry=registry,
        max_steps=2,
    )
    resultado = await loop.run("Loop infinito")
    assert resultado.pasos == 2


@pytest.mark.asyncio
async def test_run_acumula_costes(registry):
    loop = AgentLoop(
        llm_client=MockLLM(["TOOL:{}", "ok"]),  # segundo paso no es tool call real
        system_prompt="Eres un asistente.",
        tool_registry=registry,
        max_steps=1,
    )
    resultado = await loop.run("x")
    assert resultado.cost.iteraciones >= 1


@pytest.mark.asyncio
async def test_agent_loop_malformed_tool_arguments(registry: ToolRegistry) -> None:
    """Un tool call con argumentos inválidos debe reportar el error sin abortar."""
    llm_client = MockLLMClient(
        respuesta_fija="Voy a leer.",
        tool_calls=[
            {
                "id": "tc_1",
                "function": {
                    "name": "read",
                    "arguments": "no es json",
                },
            }
        ],
    )
    agent = AgentLoop(
        llm_client=llm_client,
        system_prompt="Eres un asistente.",
        tool_registry=registry,
        max_steps=2,
    )

    result = await agent.run("lee un archivo", context_lines=[])

    assert result.pasos == 2
    tool_messages = [m for m in result.historial if m.get("role") == "tool"]
    assert len(tool_messages) == 2
    for mensaje in tool_messages:
        content = mensaje.get("content", "")
        assert "Argumentos de tool inválidos" in content
