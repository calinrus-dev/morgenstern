"""Tests para la creación estructural y sus tools."""

from __future__ import annotations

import pytest

from herramientas.services import (
    HumanConfirmationRequiredError,
    StructureService,
    TaskRegistry,
    ToolRegistry,
)


@pytest.fixture
def registry(tmp_path, monkeypatch):
    from herramientas import bricks
    from herramientas import paths as paths_mod

    monkeypatch.setattr(paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
    monkeypatch.setattr(bricks, "ROOT_DIR", tmp_path)
    proyecto = "test_ip"
    (tmp_path / "proyectos" / proyecto / "arcos" / "acto_1" / "capitulos" / "01").mkdir(
        parents=True
    )
    return ToolRegistry(proyecto=proyecto, task_registry=TaskRegistry())


@pytest.mark.asyncio
async def test_tool_init_project_pide_confirmacion(registry):
    with pytest.raises(HumanConfirmationRequiredError) as exc_info:
        await registry.execute("init_project", {"slug": "nueva_ip", "nombre": "Nueva IP"})
    assert exc_info.value.tool_name == "init_project"
    assert exc_info.value.task_id == "nueva_ip"
    assert exc_info.value.arguments["slug"] == "nueva_ip"
    assert "Nueva IP" in exc_info.value.preview


@pytest.mark.asyncio
async def test_tool_create_arc_pide_confirmacion(registry):
    with pytest.raises(HumanConfirmationRequiredError) as exc_info:
        await registry.execute("create_arc", {"slug": "genesis", "titulo": "Génesis"})
    assert exc_info.value.tool_name == "create_arc"
    assert exc_info.value.arguments["slug"] == "genesis"
    assert "Génesis" in exc_info.value.preview


@pytest.mark.asyncio
async def test_tool_create_chapter_pide_confirmacion(registry):
    with pytest.raises(HumanConfirmationRequiredError) as exc_info:
        await registry.execute(
            "create_chapter",
            {"arco": "acto_1", "slug": "despertar", "titulo": "El Despertar"},
        )
    assert exc_info.value.tool_name == "create_chapter"
    assert exc_info.value.arguments["arco"] == "acto_1"
    assert exc_info.value.arguments["slug"] == "despertar"


@pytest.mark.asyncio
async def test_tool_create_character_pide_confirmacion(registry):
    with pytest.raises(HumanConfirmationRequiredError) as exc_info:
        await registry.execute("create_character", {"nombre": "Aleria", "rol": "protagonista"})
    assert exc_info.value.tool_name == "create_character"
    assert exc_info.value.arguments["nombre"] == "Aleria"
    assert exc_info.value.arguments["rol"] == "protagonista"


@pytest.mark.asyncio
async def test_tool_create_artifact_guarda_diff_preview(registry, tmp_path):
    from herramientas import paths as paths_mod

    with pytest.raises(HumanConfirmationRequiredError) as exc_info:
        await registry.execute(
            "create_artifact",
            {
                "arco": "acto_1",
                "capitulo": "01",
                "tipo": "redaccion",
                "contenido": "# Capítulo\n\nTexto de prueba.",
            },
        )
    assert exc_info.value.tool_name == "create_artifact"
    ruta_diff = (
        paths_mod.ruta_memoria(registry.proyecto)
        / "pending_diffs"
        / f"{exc_info.value.task_id}.diff"
    )
    assert ruta_diff.exists()


def test_preview_init_project_incluye_esquema():
    svc = StructureService()
    preview = svc.preview_init_project(
        slug="manual_test",
        nombre="Manual de prueba",
        tipo_obra="manual_tecnico",
        objetivo="Enseñar Python avanzado",
    )
    assert "manual_tecnico" in preview
    assert "Manual técnico" in preview
    assert "tecnico" in preview
    assert "Enseñar Python avanzado" in preview


def test_preview_init_project_ficcion_muestra_genero():
    svc = StructureService()
    preview = svc.preview_init_project(
        slug="novela_test",
        tipo_obra="novela",
        genero="ciencia_ficcion",
    )
    assert "ciencia_ficcion" in preview
    assert "Género" in preview


def test_init_project_crea_config_con_tipo_obra(tmp_path, monkeypatch):
    from herramientas import bricks
    from herramientas import paths as paths_mod

    monkeypatch.setattr(paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
    monkeypatch.setattr(bricks, "ROOT_DIR", tmp_path)

    svc = StructureService()
    svc.init_project(
        slug="manual_test",
        nombre="Manual de prueba",
        tipo_obra="manual_tecnico",
        objetivo="Aprender testing",
    )
    config = tmp_path / "proyectos" / "manual_test" / "config_proyecto.md"
    assert config.exists()
    texto = config.read_text(encoding="utf-8")
    assert "manual_tecnico" in texto
    assert "Aprender testing" in texto


def test_init_project_crea_config_con_voz_y_narrador(tmp_path, monkeypatch):
    from herramientas import bricks
    from herramientas import paths as paths_mod

    monkeypatch.setattr(paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
    monkeypatch.setattr(bricks, "ROOT_DIR", tmp_path)

    svc = StructureService()
    svc.init_project(
        slug="obra_test",
        tipo_obra="novela",
        voz="irónica",
        narrador="primera_persona",
    )
    config = tmp_path / "proyectos" / "obra_test" / "config_proyecto.md"
    texto = config.read_text(encoding="utf-8")
    assert "irónica" in texto
    assert "primera_persona" in texto


@pytest.mark.asyncio
async def test_tool_create_container_pide_confirmacion(registry, tmp_path):
    monkeypatch = registry.task_registry  # noqa: F841
    with pytest.raises(HumanConfirmationRequiredError) as exc_info:
        await registry.execute(
            "create_container",
            {"tipo": "arco", "slug": "genesis", "titulo": "Génesis"},
        )
    assert exc_info.value.tool_name == "create_container"
    assert "Génesis" in exc_info.value.preview


@pytest.mark.asyncio
async def test_tool_update_system_prompt_pide_confirmacion(registry):
    with pytest.raises(HumanConfirmationRequiredError) as exc_info:
        await registry.execute(
            "update_system_prompt",
            {"contenido": "# Nuevo prompt"},
        )
    assert exc_info.value.tool_name == "update_system_prompt"
    assert "Nuevo prompt" in exc_info.value.arguments["contenido"]


@pytest.mark.asyncio
async def test_tool_status_muestra_esquema(registry):
    resultado = await registry.execute("status", {})
    assert resultado["ok"] is True
    assert "novela" in resultado["resultado"]
