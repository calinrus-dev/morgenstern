"""Tests de tool_create_artifact con slugs multinivel (y wrapper legacy arco/capitulo)."""

from __future__ import annotations

from pathlib import Path

import pytest

from herramientas import bricks
from herramientas import paths as paths_mod
from herramientas.services import (
    ArtifactService,
    HumanConfirmationRequiredError,
    TaskRegistry,
    ToolRegistry,
    ToolRegistryError,
)
from herramientas.services.tooling.executor_write import tool_create_artifact


@pytest.fixture
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
    monkeypatch.setattr(bricks, "ROOT_DIR", tmp_path)
    return tmp_path


@pytest.mark.asyncio
async def test_create_artifact_esquema_tres_niveles(root: Path) -> None:
    """Un artefacto en un esquema parte/capítulo/sección usa los 3 slugs."""
    proyecto = "manual_ip"
    base = root / "proyectos" / proyecto
    base.mkdir(parents=True)
    (base / "config_proyecto.md").write_text(
        "- **Tipo de obra:** manual_tecnico\n", encoding="utf-8"
    )
    hoja = base / "partes" / "001_p" / "capitulos" / "001_c" / "secciones" / "001_s"
    hoja.mkdir(parents=True)

    registry = ToolRegistry(proyecto=proyecto, task_registry=TaskRegistry())
    with pytest.raises(HumanConfirmationRequiredError) as exc_info:
        await registry.execute(
            "create_artifact",
            {
                "slugs": ["001_p", "001_c", "001_s"],
                "tipo": "redaccion",
                "contenido": "# Sección\n\nTexto técnico.",
            },
        )
    assert exc_info.value.tool_name == "create_artifact"
    assert exc_info.value.arguments["slugs"] == ["001_p", "001_c", "001_s"]

    ruta_diff = (
        paths_mod.ruta_memoria(proyecto) / "pending_diffs" / f"{exc_info.value.task_id}.diff"
    )
    assert ruta_diff.exists()


@pytest.mark.asyncio
async def test_create_artifact_legacy_arco_capitulo(root: Path) -> None:
    """La firma legacy arco/capitulo sigue funcionando como wrapper de slugs."""
    proyecto = "novela_ip"
    cap = root / "proyectos" / proyecto / "arcos" / "001_a" / "capitulos" / "001_c"
    cap.mkdir(parents=True)

    registry = ToolRegistry(proyecto=proyecto, task_registry=TaskRegistry())
    with pytest.raises(HumanConfirmationRequiredError) as exc_info:
        await registry.execute(
            "create_artifact",
            {
                "arco": "001_a",
                "capitulo": "001_c",
                "tipo": "redaccion",
                "contenido": "# Cap\n\nTexto.",
            },
        )
    assert exc_info.value.arguments["slugs"] == ["001_a", "001_c"]
    assert exc_info.value.arguments["arco"] == "001_a"
    assert exc_info.value.arguments["capitulo"] == "001_c"


@pytest.mark.asyncio
async def test_create_artifact_sin_slugs_ni_legacy_falla(root: Path) -> None:
    proyecto = "novela_ip2"
    (root / "proyectos" / proyecto).mkdir(parents=True)
    svc = ArtifactService(proyecto)
    with pytest.raises(ToolRegistryError, match="obligatorios"):
        await tool_create_artifact(
            tipo="redaccion",
            contenido="texto",
            proyecto=proyecto,
            artifact_service=svc,
        )
