"""Tests de regresión para la v2.1.0: tool calling nativo, regex tolerante y costes."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from herramientas import paths as paths_mod
from herramientas.providers import LLMClient, RespuestaLLM
from herramientas.services import (
    AgentLoop,
    DashboardService,
    FlightMode,
    StateMachine,
    TaskRegistry,
    ToolRegistry,
    calcular_coste_exacto,
    extraer_comando_jaula,
)


class MockLLMNative(LLMClient):
    """Mock que simula respuestas nativas con tool_calls."""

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
            tokens_entrada=sum(len(str(m.get("content", "")).encode("utf-8")) for m in mensajes)
            // 4,
            tokens_salida=len(texto.encode("utf-8")) // 4,
            modelo="mock",
            proveedor="mock",
            tool_calls=list(tool_calls),
        )


@pytest.fixture
def tmp_proyecto(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
    from herramientas import compilador as comp_mod

    monkeypatch.setattr(comp_mod, "ROOT_DIR", tmp_path)
    proyecto = "test_ip"
    (paths_mod.ruta_proyecto(proyecto) / "arcos" / "acto_1" / "capitulos" / "01").mkdir(
        parents=True
    )
    return proyecto


@pytest.fixture
def registry(tmp_proyecto):
    return ToolRegistry(proyecto=tmp_proyecto, task_registry=TaskRegistry())


def test_parche_regex_tolera_metatexto_y_bloques_codigo():
    """Garantiza que el hotfix v2.0.1 extrae el JSON oculto entre parrafadas o bloques markdown."""
    texto_sucio = (
        "Por supuesto, voy a proceder con la lectura del documento.\n"
        "Aquí tienes el comando técnico:\n"
        'TOOL: {"nombre": "read", "argumentos": {"ruta": "mundo/genero.md"}}\n'
        "Espero que los datos te sirvan para la auditoría."
    )
    comando = extraer_comando_jaula(texto_sucio)
    assert comando is not None
    assert comando["nombre"] == "read"
    assert comando["argumentos"]["ruta"] == "mundo/genero.md"


def test_limite_reintentos_auto_frena_bucle_y_muta_a_halted():
    """
    Valida que si el validador tira error 3 veces seguidas en piloto automático,
    la TUI se congela por seguridad.
    """
    sm = StateMachine()
    sm.cambiar_modo(FlightMode.AUTO_RUNNING)

    # Simular 3 fallos consecutivos del pipeline de validación interna
    for _ in range(3):
        sm.registrar_fallo_autovalidacion()

    # El sistema debe auto-protegerse bloqueando el piloto automático para no desangrar la billetera
    assert sm.modo_actual == FlightMode.AUTO_HALTED


def test_esquema_openai_incluye_palancas(registry):
    """El esquema nativo para OpenAI/Kimi expone todas las palancas."""
    esquema = registry.obtener_esquema_herramientas_openai()
    nombres = {tool["function"]["name"] for tool in esquema}
    assert nombres == {
        "read",
        "create_artifact",
        "edit_staging",
        "init_project",
        "create_container",
        "update_system_prompt",
        "status",
        "create_arc",
        "create_chapter",
        "create_character",
        "audit",
        "plan",
        "search_lore",
        "compile_verify",
    }
    for tool in esquema:
        assert tool["type"] == "function"
        assert "parameters" in tool["function"]
        assert "required" in tool["function"]["parameters"]


def test_esquema_anthropic_incluye_palancas(registry):
    """El esquema nativo para Anthropic expone todas las palancas."""
    esquema = registry.obtener_esquema_herramientas_anthropic()
    nombres = {tool["name"] for tool in esquema}
    assert nombres == {
        "read",
        "create_artifact",
        "edit_staging",
        "init_project",
        "create_container",
        "update_system_prompt",
        "status",
        "create_arc",
        "create_chapter",
        "create_character",
        "audit",
        "plan",
        "search_lore",
        "compile_verify",
    }
    for tool in esquema:
        assert "input_schema" in tool


@pytest.mark.asyncio
async def test_agent_loop_tool_calling_nativo_lee_archivo(registry, tmp_proyecto):
    """El bucle ejecuta una tool call nativa y continúa hasta la respuesta final."""
    ruta_proyecto = paths_mod.ruta_proyecto(tmp_proyecto)
    (ruta_proyecto / "notas.md").write_text("Contenido nativo", encoding="utf-8")

    tool_calls = [
        [
            {
                "id": "call_1",
                "function": {
                    "name": "read",
                    "arguments": json.dumps({"ruta": "notas.md"}),
                },
            }
        ]
    ]
    llm = MockLLMNative(
        respuestas=["", "Aquí tienes el contenido leído."],
        tool_calls_por_paso=tool_calls,
    )
    loop = AgentLoop(
        llm_client=llm,
        system_prompt="Eres un asistente.",
        tool_registry=registry,
        max_steps=3,
    )
    resultado = await loop.run("Lee notas.md")
    assert resultado.texto == "Aquí tienes el contenido leído."
    assert resultado.pasos == 2
    assert any(m.get("role") == "tool" for m in resultado.historial)


def test_calcular_coste_exacto_openai_gpt4o():
    coste = calcular_coste_exacto("openai", "gpt-4o", 1_000_000, 500_000)
    assert coste == pytest.approx(2.50 + 5.00, 0.001)


def test_calcular_coste_exacto_desconocido_devuelve_cero():
    assert calcular_coste_exacto("desconocido", "modelo-x", 1_000_000, 1_000_000) == 0.0


def test_dashboard_agrega_coste_exacto(tmp_proyecto):
    """El dashboard acumula costes calculados con la matriz real."""
    dashboard = DashboardService(tmp_proyecto)
    snapshot = dashboard.agregar_coste(
        tokens_in=2_000_000,
        tokens_out=1_000_000,
        coste_usd=calcular_coste_exacto("openai", "gpt-4o", 2_000_000, 1_000_000),
    )
    assert snapshot.dinero_quemado_usd == pytest.approx(5.00 + 10.00, 0.001)


def test_crear_cliente_llm_grok(monkeypatch):
    """crear_cliente_llm('grok') debe instanciar GrokClient con sus valores por defecto."""
    monkeypatch.setenv("GROK_API_KEY", "xai-test-key")
    from herramientas.providers import GrokClient, crear_cliente_llm

    client = crear_cliente_llm("grok")
    assert isinstance(client, GrokClient)
    assert client.api_key == "xai-test-key"
    assert client.base_url == "https://api.x.ai/v1"


def test_crear_cliente_llm_grok_fallback_key(monkeypatch):
    """GrokClient debe soportar XAI_API_KEY como fallback si GROK_API_KEY no está definida."""
    monkeypatch.delenv("GROK_API_KEY", raising=False)
    monkeypatch.setenv("XAI_API_KEY", "xai-fallback-key")
    from herramientas.providers import GrokClient

    client = GrokClient()
    assert client.api_key == "xai-fallback-key"


@pytest.mark.asyncio
async def test_create_artifact_pide_confirmacion_y_crea_staging(registry, tmp_proyecto):
    """create_artifact genera un artefacto y lanza HumanConfirmationRequiredError."""
    from herramientas.services import HumanConfirmationRequiredError

    with pytest.raises(HumanConfirmationRequiredError) as exc_info:
        await registry.execute(
            "create_artifact",
            {
                "arco": "acto_1",
                "capitulo": "01",
                "tipo": "redaccion",
                "contenido": "# Capítulo\n\nTexto generado.",
            },
        )
    assert exc_info.value.tool_name == "create_artifact"
    assert exc_info.value.task_id.startswith("acto_1_01_")

    from herramientas.services import ArtifactService

    artefactos = ArtifactService(tmp_proyecto).listar_artefactos()
    assert any(a.task_id == exc_info.value.task_id for a in artefactos)


@pytest.mark.asyncio
async def test_agent_loop_pausa_en_confirmacion_humana(tmp_proyecto):
    """El bucle del agente devuelve pending_confirmation cuando una tool lo solicita."""
    from herramientas.services import HumanConfirmationRequiredError

    class ToolQuePideConfirmacion:
        def __init__(self) -> None:
            self.proyecto = tmp_proyecto
            self.task_registry = TaskRegistry()
            self.artifact_service = None

        def schema(self):
            return [{"nombre": "create_artifact", "parametros": {}, "descripcion": "x"}]

        def renderizar_esquema(self):
            return ""

        def obtener_esquema_herramientas_openai(self):
            return []

        async def execute(self, nombre, argumentos):
            raise HumanConfirmationRequiredError(
                tool_name="create_artifact",
                task_id="t_123",
                preview="diff preview",
            )

    class LLMQueLlamaTool(MockLLMNative):
        async def llamar_llm_nativo(self, mensajes, esquema_tools=None):
            return RespuestaLLM(
                texto="",
                tokens_entrada=1,
                tokens_salida=1,
                modelo="mock",
                proveedor="mock",
                tool_calls=[
                    {
                        "id": "call_1",
                        "function": {
                            "name": "create_artifact",
                            "arguments": json.dumps({}),
                        },
                    }
                ],
            )

    agente = AgentLoop(
        llm_client=LLMQueLlamaTool(),
        system_prompt="test",
        tool_registry=ToolQuePideConfirmacion(),
        max_steps=3,
    )
    resultado = await agente.run("escribe")
    assert resultado.pending_confirmation is not None
    assert resultado.pending_confirmation["task_id"] == "t_123"
