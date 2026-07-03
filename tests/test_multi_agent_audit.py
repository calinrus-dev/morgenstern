"""Tests del panel de auditoría multi-agente."""

from __future__ import annotations

import pytest

from herramientas.api_client import LLMClient, RespuestaLLM
from herramientas.services import MultiAgentAuditor


class MockLLM(LLMClient):
    """Cliente LLM programable para tests de auditoría."""

    def __init__(self, respuestas: list[str]) -> None:
        self.respuestas = list(respuestas)
        self._index = 0
        self.llamadas = 0

    async def generate(self, system_prompt: str, user_prompt: str) -> RespuestaLLM:
        texto = self.respuestas[self._index % len(self.respuestas)]
        self._index += 1
        self.llamadas += 1
        return RespuestaLLM(
            texto=texto,
            tokens_entrada=len(user_prompt.encode("utf-8")) // 4,
            tokens_salida=len(texto.encode("utf-8")) // 4,
            modelo="mock",
            proveedor="mock",
        )


def _veredicto(aprobado: bool, fallos: list[str], gravedad: str) -> str:
    import json

    return json.dumps(
        {"aprobado": aprobado, "fallos": fallos, "gravedad": gravedad},
        ensure_ascii=False,
    )


@pytest.mark.asyncio
async def test_panel_aprueba_cuando_todos_aprueban() -> None:
    respuestas = [
        _veredicto(True, [], "menor"),
        _veredicto(True, [], "menor"),
        _veredicto(True, [], "menor"),
        '{"veredicto": "APROBADO", "nota_editorial": "Sólido."}',
    ]
    auditor = MultiAgentAuditor(
        llm_client=MockLLM(respuestas),
        proyecto="p",
        arco="a",
        capitulo="c",
    )

    resultado = await auditor.auditar("Texto de capítulo")

    assert resultado.aprobado is True
    assert resultado.fallos == []
    assert resultado.metadata["veredicto"] == "APROBADO"
    assert len(resultado.metadata["especialistas"]) == 3


@pytest.mark.asyncio
async def test_panel_rechaza_si_fallo_critico() -> None:
    respuestas = [
        _veredicto(True, [], "menor"),
        _veredicto(False, ["El protagonista usa magia que no domina aún"], "critico"),
        _veredicto(True, [], "menor"),
        '{"veredicto": "RECHAZADO", "razones": ["violación de canon"]}',
    ]
    auditor = MultiAgentAuditor(
        llm_client=MockLLM(respuestas),
        proyecto="p",
        arco="a",
        capitulo="c",
    )

    resultado = await auditor.auditar("Texto de capítulo")

    assert resultado.aprobado is False
    assert "violación de canon" in resultado.fallos


@pytest.mark.asyncio
async def test_panel_rechaza_si_sintesis_rechaza() -> None:
    respuestas = [
        _veredicto(True, [], "menor"),
        _veredicto(True, [], "menor"),
        _veredicto(True, ["ritmo un poco lento al inicio"], "menor"),
        '{"veredicto": "RECHAZADO", "razones": ["ritmo insuficiente"]}',
    ]
    auditor = MultiAgentAuditor(
        llm_client=MockLLM(respuestas),
        proyecto="p",
        arco="a",
        capitulo="c",
    )

    resultado = await auditor.auditar("Texto de capítulo")

    assert resultado.aprobado is False


@pytest.mark.asyncio
async def test_panel_rechaza_si_sintesis_no_devuelve_json() -> None:
    respuestas = [
        _veredicto(True, [], "menor"),
        _veredicto(True, [], "menor"),
        _veredicto(True, [], "menor"),
        "Lo siento, no puedo decidir.",
    ]
    auditor = MultiAgentAuditor(
        llm_client=MockLLM(respuestas),
        proyecto="p",
        arco="a",
        capitulo="c",
    )

    resultado = await auditor.auditar("Texto de capítulo")

    assert resultado.aprobado is False
    assert "parseable" in resultado.fallos[0]


@pytest.mark.asyncio
async def test_especialista_json_invalido_se_convierte_en_critico() -> None:
    respuestas = [
        "no es json",
        _veredicto(True, [], "menor"),
        _veredicto(True, [], "menor"),
        '{"veredicto": "RECHAZADO", "razones": ["auditor caído"]}',
    ]
    auditor = MultiAgentAuditor(
        llm_client=MockLLM(respuestas),
        proyecto="p",
        arco="a",
        capitulo="c",
    )

    resultado = await auditor.auditar("Texto de capítulo")

    assert resultado.aprobado is False
    assert any("Error del especialista" in str(f) for f in resultado.fallos)


@pytest.mark.asyncio
async def test_auditar_soporta_bloque_markdown_json() -> None:
    respuestas = [
        "```json\n" + _veredicto(True, [], "menor") + "\n```",
        _veredicto(True, [], "menor"),
        _veredicto(True, [], "menor"),
        '```json\n{"veredicto": "APROBADO"}\n```',
    ]
    auditor = MultiAgentAuditor(
        llm_client=MockLLM(respuestas),
        proyecto="p",
        arco="a",
        capitulo="c",
    )

    resultado = await auditor.auditar("Texto de capítulo")

    assert resultado.aprobado is True
