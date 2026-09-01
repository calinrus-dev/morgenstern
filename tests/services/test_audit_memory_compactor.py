"""Tests de auditoría: esquema canónico de mensajes y ruta de resúmenes.

Cubre:
- Unificación del esquema de mensajes a ``role``/``content`` con lectura
  tolerante del formato legacy ``rol``/``mensaje`` en ``MemoryCompactor``.
- Escritura de resúmenes en ``proyectos/<slug>/.agentes/memoria/`` (la ruta
  de ``paths.ruta_memoria``) y lectura con fallback a la ubicación legacy
  ``<capitulo>/memoria/`` sin migrar ni borrar archivos.
"""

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
def tmp_proyecto(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    monkeypatch.setattr(paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
    proyecto = "test_ip"
    (paths_mod.ruta_proyecto(proyecto) / "arcos" / "acto_1" / "capitulos" / "01").mkdir(
        parents=True
    )
    return proyecto


def test_contar_tokens_acepta_ambos_esquemas() -> None:
    compactor = MemoryCompactor(threshold_tokens=10)
    legacy = [{"rol": "user", "mensaje": "a" * 100}]
    canonico = [{"role": "user", "content": "a" * 100}]
    assert compactor.necesita_compactar(legacy)
    assert compactor.necesita_compactar(canonico)


@pytest.mark.asyncio
async def test_compactar_escribe_esquema_canonico(tmp_proyecto: str) -> None:
    compactor = MemoryCompactor(llm_client=MockLLM("Resumen"), mensajes_contexto=1)
    historial = [
        {"rol": "user", "mensaje": "Antiguo"},
        {"rol": "user", "mensaje": "Reciente"},
    ]
    await compactor.compactar(
        historial, proyecto=tmp_proyecto, arco="acto_1", capitulo="01"
    )
    # El mensaje de resumen inyectado usa el esquema canónico.
    assert historial[0] == {"role": "system", "content": "Resumen previo: Resumen"}
    # El mensaje conservado mantiene su formato original (lectura tolerante).
    assert historial[1] == {"rol": "user", "mensaje": "Reciente"}


@pytest.mark.asyncio
async def test_resumen_manual_con_esquema_legacy(tmp_proyecto: str) -> None:
    compactor = MemoryCompactor(mensajes_contexto=1)
    historial = [
        {"rol": "user", "mensaje": "Mensaje 1"},
        {"rol": "agente", "mensaje": "Respuesta 1"},
        {"role": "user", "content": "Mensaje 2"},
    ]
    resultado = await compactor.compactar(
        historial,
        proyecto=tmp_proyecto,
        arco="acto_1",
        capitulo="01",
        sesion="default",
    )
    assert "user:" in resultado.resumen
    assert "agente:" in resultado.resumen


@pytest.mark.asyncio
async def test_resumen_se_guarda_en_ruta_memoria(tmp_proyecto: str) -> None:
    compactor = MemoryCompactor(llm_client=MockLLM("Resumen"), mensajes_contexto=1)
    historial = [
        {"role": "user", "content": "Antiguo"},
        {"role": "user", "content": "Reciente"},
    ]
    resultado = await compactor.compactar(
        historial, proyecto=tmp_proyecto, arco="acto_1", capitulo="01"
    )
    esperada = paths_mod.ruta_memoria(tmp_proyecto) / "resumen_default.md"
    assert resultado.ruta_resumen == esperada
    assert esperada.exists()
    # La ubicación legacy (<capitulo>/memoria/) ya no recibe resúmenes nuevos.
    legacy = (
        paths_mod.ruta_proyecto(tmp_proyecto)
        / "arcos"
        / "acto_1"
        / "capitulos"
        / "01"
        / "memoria"
        / "resumen_default.md"
    )
    assert not legacy.exists()


def test_cargar_resumen_fallback_legacy(tmp_proyecto: str) -> None:
    """Un resumen en la ubicación vieja se lee como fallback sin migrarlo."""
    legacy = (
        paths_mod.ruta_proyecto(tmp_proyecto)
        / "arcos"
        / "acto_1"
        / "capitulos"
        / "01"
        / "memoria"
        / "resumen_default.md"
    )
    legacy.parent.mkdir(parents=True, exist_ok=True)
    legacy.write_text("# Resumen legacy", encoding="utf-8")

    resumen = MemoryCompactor.cargar_resumen(tmp_proyecto, "acto_1", "01")
    assert resumen == "# Resumen legacy"
    # El archivo legacy sigue en su sitio (no se migra ni se borra).
    assert legacy.exists()
    assert not (paths_mod.ruta_memoria(tmp_proyecto) / "resumen_default.md").exists()


def test_cargar_resumen_prefiere_ubicacion_canonica(tmp_proyecto: str) -> None:
    canonica = paths_mod.ruta_memoria(tmp_proyecto) / "resumen_default.md"
    canonica.parent.mkdir(parents=True, exist_ok=True)
    canonica.write_text("# Resumen canónico", encoding="utf-8")
    legacy = (
        paths_mod.ruta_proyecto(tmp_proyecto)
        / "arcos"
        / "acto_1"
        / "capitulos"
        / "01"
        / "memoria"
        / "resumen_default.md"
    )
    legacy.parent.mkdir(parents=True, exist_ok=True)
    legacy.write_text("# Resumen legacy", encoding="utf-8")

    resumen = MemoryCompactor.cargar_resumen(tmp_proyecto, "acto_1", "01")
    assert resumen == "# Resumen canónico"


def test_cargar_resumen_inexistente(tmp_proyecto: str) -> None:
    assert MemoryCompactor.cargar_resumen(tmp_proyecto, "acto_1", "01") is None
