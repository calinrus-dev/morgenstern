"""Tests del agente auto-curativo de parches textuales."""

from __future__ import annotations

import json

import pytest

from herramientas.api_client import MockLLMClient
from herramientas.services.patch_agent import PatchAgent, PatchAgentError


def _parche_json(ubicacion: str, reemplazo: str, justificacion: str = "corrección") -> str:
    return json.dumps(
        {
            "ubicacion": ubicacion,
            "reemplazo": reemplazo,
            "justificacion": justificacion,
        }
    )


@pytest.mark.asyncio
async def test_generar_y_aplicar_parche_simple():
    texto = "El héroe blandía una espada de madera."
    parche_respuesta = _parche_json(
        ubicacion="espada de madera",
        reemplazo="espada de acero",
        justificacion="Las espadas de madera no son efectivas.",
    )
    agente = PatchAgent(MockLLMClient(respuesta_fija=parche_respuesta))

    parche = await agente.generar_parche(
        texto,
        fallos=["el arma del héroe no es creíble"],
        contexto_canon=None,
    )

    assert parche["ubicacion"] == "espada de madera"
    assert parche["reemplazo"] == "espada de acero"
    assert "auto" not in parche["justificacion"].lower()

    corregido = agente.aplicar_parche(texto, parche)
    assert "espada de acero" in corregido
    assert "espada de madera" not in corregido


@pytest.mark.asyncio
async def test_aplicar_parche_no_encontrado_levanta_error():
    agente = PatchAgent(MockLLMClient())
    parche = {
        "ubicacion": "texto inexistente",
        "reemplazo": "nuevo texto",
        "justificacion": "no aplica",
    }

    with pytest.raises(PatchAgentError, match="No se encontró la ubicación"):
        agente.aplicar_parche("El dragón durmió.", parche)


@pytest.mark.asyncio
async def test_generar_parche_json_invalido_levanta_error():
    agente = PatchAgent(MockLLMClient(respuesta_fija="esto no es json"))

    with pytest.raises(PatchAgentError, match="JSON"):
        await agente.generar_parche("Texto", fallos=["fallo"])


def test_aplicar_parche_solo_primera_ocurrencia():
    agente = PatchAgent(MockLLMClient())
    texto = "foo foo foo"
    parche = {"ubicacion": "foo", "reemplazo": "bar", "justificacion": "test"}

    resultado = agente.aplicar_parche(texto, parche)
    assert resultado == "bar foo foo"
