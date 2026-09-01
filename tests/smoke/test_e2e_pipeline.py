"""Smoke test E2E del pipeline de producción sin APIs reales.

Recorre el flujo completo con el proveedor LLM mock sobre un proyecto
temporal en ``tmp_path``:

1. ``init`` del proyecto vía Bricks.
2. Creación de arco + capítulo vía Bricks.
3. Autopilot real (``AutopilotWorker``) con ``MockLLMClient`` y auditoría
   real offline (``ValidadorMorgenstern``) que debe pasar.
4. Exportación a EPUB con ``CompiladorEPUB`` real y verificación de
   contenido.

Es determinista, no toca proyectos reales del usuario y no hace red.
"""

from __future__ import annotations

import zipfile
from pathlib import Path

import pytest

from herramientas import bricks as bricks_mod
from herramientas import compilador as compilador_mod
from herramientas import paths as paths_mod
from herramientas import validadores as validadores_mod
from herramientas.compilador import CompiladorEPUB
from herramientas.providers import MockLLMClient, RespuestaLLM
from herramientas.services import (
    ArtifactService,
    AutopilotWorker,
    FlightMode,
    PatchAgent,
    StateMachine,
    StructureService,
    Task,
    TaskRegistry,
)
from herramientas.services.tooling import ToolRegistry

FRASE_SEMILLA = "El faro de obsidiana brillaba sobre el acantilado"


def _texto_capitulo() -> str:
    """Genera un capítulo determinista que supera la auditoría offline."""
    escena1 = (
        f"{FRASE_SEMILLA} mientras la marea cantaba contra las rocas "
        "del puerto viejo. "
    ) * 40
    escena2 = (
        "La guardiana cerro el diario de a bordo y juro que nadie cruzaria "
        "el umbral sin pagar el peaje de sal. "
    ) * 40
    return (
        "# El faro de obsidiana\n\n"
        + escena1.strip()
        + "\n\n***\n\n"
        + escena2.strip()
        + "\n\n<!-- RESUMEN_CAPITULO -->\n"
        + "- **Posición en el arco:** 1\n"
    )


def _texto_seccion_tecnica() -> str:
    """Genera una sección técnica completa para un esquema de tres niveles."""
    parrafo = (
        "La instalación separa configuración, validación y ejecución para que cada "
        "paso pueda comprobarse de forma independiente antes de continuar. "
    ) * 90
    return (
        "# Preparación del entorno\n\n"
        + parrafo.strip()
        + "\n\n<!-- RESUMEN_SECCION -->\n"
        + "- **Objetivo:** preparar un entorno reproducible.\n"
    )


@pytest.mark.smoke
@pytest.mark.asyncio
async def test_e2e_pipeline_completo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """init -> arco/capítulo -> autopilot (LLM mock) -> EPUB real."""
    # Aislar el monorepo en tmp_path: ningún proyecto real se toca.
    monkeypatch.setattr(paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
    monkeypatch.setattr(bricks_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(compilador_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(validadores_mod, "ROOT_DIR", tmp_path)
    # Entorno determinista: proveedor mock y sin límite de presupuesto diario.
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    monkeypatch.setenv("LLM_DAILY_BUDGET_LIMIT", "")
    monkeypatch.delenv("MORGENSTERN_USE_MULTI_AGENT_AUDIT", raising=False)
    monkeypatch.delenv("MORGENSTERN_USE_CANON_GUARD", raising=False)

    slug = "smoke_e2e"

    # 1. init del proyecto vía Bricks.
    ruta_proyecto = bricks_mod.init_proyecto(slug, nombre="Obra Smoke E2E")
    assert (ruta_proyecto / "config_proyecto.md").exists()

    # 2. Crear arco + capítulo.
    ruta_arco = bricks_mod.crear_arco(slug, slug="genesis", titulo="El Génesis")
    ruta_capitulo = bricks_mod.crear_capitulo(
        slug, ruta_arco.name, slug="despertar", titulo="El Despertar"
    )
    assert ruta_capitulo.parent.parent == ruta_arco

    # 3. Autopilot real con una tarea y LLM mock.
    registry = TaskRegistry()
    tarea = registry.agregar(
        slug,
        ruta_arco.name,
        ruta_capitulo.name,
        modo="escritura",
        descripcion="smoke e2e",
    )
    registry.aprobar(tarea.id)

    llm_mock = MockLLMClient(respuesta_fija=_texto_capitulo())

    async def _generar(task: Task) -> RespuestaLLM:
        return await llm_mock.generate("system", f"Redacta {task.slugs}")

    artifact_service = ArtifactService(slug)
    tool_registry = ToolRegistry(
        slug,
        registry,
        artifact_service=artifact_service,
        structure_service=StructureService(slug),
    )
    state_machine = StateMachine(FlightMode.AUTO_RUNNING)
    worker = AutopilotWorker(
        state_machine=state_machine,
        task_registry=registry,
        artifact_service=artifact_service,
        tool_registry=tool_registry,
        generar_borrador=_generar,
        max_intentos=1,
        patch_agent=PatchAgent(MockLLMClient()),
    )

    await worker.run()

    assert state_machine.modo_actual == FlightMode.MANUAL
    assert registry.tareas[tarea.id].status.value == "completed"
    versiones = sorted(ruta_capitulo.glob("texto_v*.md"))
    assert versiones, "El autopilot no aplicó ninguna versión de texto"
    assert FRASE_SEMILLA in versiones[-1].read_text(encoding="utf-8")

    # 4. Export a EPUB con el compilador real.
    salida = tmp_path / "salida" / "obra_smoke.epub"
    salida.parent.mkdir(parents=True)
    compilador = CompiladorEPUB(slug, titulo="Obra Smoke E2E", autor="MORGENSTERN")
    ruta_epub = compilador.compilar(salida)

    assert ruta_epub.exists()
    ok_epub, fallos = validadores_mod.ValidadorMorgenstern.validar_epub(ruta_epub)
    assert ok_epub, f"EPUB inválido: {fallos}"

    with zipfile.ZipFile(ruta_epub) as zf:
        html = "\n".join(
            zf.read(nombre).decode("utf-8", errors="replace")
            for nombre in zf.namelist()
            if nombre.endswith((".xhtml", ".html"))
        )
    assert FRASE_SEMILLA in html


@pytest.mark.smoke
@pytest.mark.asyncio
async def test_e2e_manual_multinivel(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Manual: init -> parte/capítulo/sección -> autopilot -> EPUB jerárquico."""
    monkeypatch.setattr(paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
    monkeypatch.setattr(bricks_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(compilador_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(validadores_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    monkeypatch.setenv("LLM_DAILY_BUDGET_LIMIT", "")
    monkeypatch.delenv("MORGENSTERN_USE_MULTI_AGENT_AUDIT", raising=False)
    monkeypatch.delenv("MORGENSTERN_USE_CANON_GUARD", raising=False)

    slug = "smoke_manual"
    bricks_mod.init_proyecto(
        slug,
        nombre="Manual Smoke",
        tipo_obra="manual_tecnico",
        esquema="manual_tecnico",
    )
    parte = bricks_mod.crear_nivel(slug, slug="fundamentos", titulo="Fundamentos")
    capitulo = bricks_mod.crear_nivel(
        slug,
        parte.name,
        slug="instalacion",
        titulo="Instalación",
    )
    seccion = bricks_mod.crear_nivel(
        slug,
        parte.name,
        capitulo.name,
        slug="preparacion",
        titulo="Preparación",
    )
    assert seccion.parent.parent == capitulo

    registry = TaskRegistry()
    tarea = registry.agregar(
        slug,
        parte.name,
        capitulo.name,
        seccion.name,
        modo="escritura",
        descripcion="smoke manual multinivel",
    )
    registry.aprobar(tarea.id)

    llm_mock = MockLLMClient(respuesta_fija=_texto_seccion_tecnica())

    async def _generar(task: Task) -> RespuestaLLM:
        return await llm_mock.generate("system", f"Redacta {task.slugs}")

    artifact_service = ArtifactService(slug)
    tool_registry = ToolRegistry(
        slug,
        registry,
        artifact_service=artifact_service,
        structure_service=StructureService(slug),
    )
    state_machine = StateMachine(FlightMode.AUTO_RUNNING)
    worker = AutopilotWorker(
        state_machine=state_machine,
        task_registry=registry,
        artifact_service=artifact_service,
        tool_registry=tool_registry,
        generar_borrador=_generar,
        max_intentos=1,
        patch_agent=PatchAgent(MockLLMClient()),
    )

    await worker.run()

    assert state_machine.modo_actual == FlightMode.MANUAL
    assert registry.tareas[tarea.id].status.value == "completed"
    versiones = sorted(seccion.glob("texto_v*.md"))
    assert len(versiones) == 1
    assert "Preparación del entorno" in versiones[0].read_text(encoding="utf-8")

    salida = tmp_path / "salida" / "manual_smoke.epub"
    salida.parent.mkdir(parents=True)
    ruta_epub = CompiladorEPUB(
        slug,
        titulo="Manual Smoke",
        autor="MORGENSTERN",
    ).compilar(salida)

    ok_epub, fallos = validadores_mod.ValidadorMorgenstern.validar_epub(ruta_epub)
    assert ok_epub, f"EPUB multinivel inválido: {fallos}"
    with zipfile.ZipFile(ruta_epub) as zf:
        html = "\n".join(
            zf.read(nombre).decode("utf-8", errors="replace")
            for nombre in zf.namelist()
            if nombre.endswith((".xhtml", ".html"))
        )
    assert "Preparación del entorno" in html
