"""Flujo editorial real con LLM simulado y proyectos temporales."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from herramientas.desktop import bridge
from herramientas.providers.mock import MockLLMClient
from herramientas.services.models import TaskStatus
from herramientas.services.task_registry import TaskRegistry


async def call(action: str, **data: Any) -> dict[str, Any]:
    return await bridge.dispatch({"action": action, **data})


@pytest.fixture
async def work() -> tuple[str, list[str]]:
    slug = (await call("create_project", title="Factoría temporal", schema="novela"))["slug"]
    await call("create_node", project=slug, title="Origen", slugs=[])
    project = await call("project", project=slug)
    arc = project["nodes"][0]["slugs"]
    await call("create_node", project=slug, title="Despertar", slugs=arc)
    project = await call("project", project=slug)
    return slug, project["nodes"][0]["children"][0]["slugs"]


@pytest.fixture
def complete_llm(monkeypatch: pytest.MonkeyPatch) -> str:
    text = "# Despertar\n\n" + ("La ciudad recordaba la luz perdida bajo el agua. " * 95)
    text += "\n\n***\n\n<!-- RESUMEN_CAPITULO -->\nLa protagonista descubre el origen del mapa."
    monkeypatch.setattr("herramientas.providers.crear_cliente_llm", lambda *a: MockLLMClient(text))
    return text


async def generated(slug: str, slugs: list[str]) -> dict[str, Any]:
    tasks = await call("factory_propose", project=slug, slugs=slugs, goal="Desarrollar la escena.")
    task = tasks["tasks"][-1]
    await call("factory_approve_task", project=slug, task_id=task["id"])
    result = await call("factory_run", project=slug, task_id=task["id"])
    return await call("factory_preview", project=slug, task_id=result["artifacts"][-1]["task_id"])


async def test_factory_requires_approval_and_applies_only_reviewed_version(
    work: tuple[str, list[str]], complete_llm: str
) -> None:
    slug, slugs = work
    first = await call("factory_propose", project=slug, slugs=slugs, goal="Crear la escena.")
    duplicate = await call("factory_propose", project=slug, slugs=slugs, goal="Otro objetivo.")
    assert len(duplicate["tasks"]) == len(first["tasks"]) == 1
    task = first["tasks"][0]
    with pytest.raises(ValueError, match="Aprueba"):
        await call("factory_run", project=slug, task_id=task["id"])
    await call("factory_approve_task", project=slug, task_id=task["id"])
    status = await call("factory_run", project=slug, task_id=task["id"])
    assert status["tasks"][0]["status"] == "completed"
    assert status["costs"]["tokens_salida"] > 0
    assert status["costs"]["iteraciones"] == 1
    assert (await call("project", project=slug))["produced"] == 0
    preview = await call("factory_preview", project=slug, task_id=status["artifacts"][0]["task_id"])
    assert preview["content"] == complete_llm
    assert "+La ciudad" in preview["diff"]
    applied = await call(
        "factory_accept",
        project=slug,
        task_id=preview["task_id"],
        revision=preview["revision"],
        baseRevision=preview["baseRevision"],
    )
    assert applied["path"].endswith("texto_v001.md")
    assert (await call("read", project=slug, path=applied["path"]))["content"] == complete_llm
    assert not (await call("factory_status", project=slug))["artifacts"]


async def test_factory_blocks_stale_review_and_archives_rejection(
    work: tuple[str, list[str]], complete_llm: str
) -> None:
    slug, slugs = work
    preview = await generated(slug, slugs)
    node = bridge.paths.ruta_nivel_hoja(slug, *slugs)
    (node / "texto_v001.md").write_text("Cambio humano.", encoding="utf-8")
    with pytest.raises(ValueError, match="manuscrito cambió"):
        await call(
            "factory_accept",
            project=slug,
            task_id=preview["task_id"],
            revision=preview["revision"],
            baseRevision=preview["baseRevision"],
        )
    archived = await call(
        "factory_decline", project=slug, task_id=preview["task_id"], revision=preview["revision"]
    )
    assert (Path(archived["archived"]) / "texto.md").read_text(encoding="utf-8") == complete_llm
    assert (node / "texto_v001.md").read_text(encoding="utf-8") == "Cambio humano."


async def test_incomplete_llm_marks_failure_without_creating_manuscript(
    work: tuple[str, list[str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    slug, slugs = work
    monkeypatch.setenv("MORGENSTERN_GENERAR_MAX_INTENTOS", "1")
    task = (await call("factory_propose", project=slug, slugs=slugs, goal="Redactar."))["tasks"][0]
    await call("factory_approve_task", project=slug, task_id=task["id"])
    with pytest.raises(Exception, match="completo"):
        await call("factory_run", project=slug, task_id=task["id"])
    status = await call("factory_status", project=slug)
    assert status["tasks"][0]["status"] == "failed"
    assert status["costs"]["tokens_salida"] > 0
    assert status["costs"]["iteraciones"] == 1
    assert status["tasks"][0]["metadata"]["error"]
    assert not status["artifacts"]
    assert not list(bridge.paths.ruta_nivel_hoja(slug, *slugs).glob("texto_v*.md"))


async def test_dashboard_read_and_metadata_preserve_live_tasks(work: tuple[str, list[str]]) -> None:
    slug, slugs = work
    registry = TaskRegistry(proyecto=slug)
    task = registry.agregar(slug, *slugs, modo="escritura")
    registry.marcar_corriendo(task.id)
    assert registry.ruta_persistencia is not None
    before = registry.ruta_persistencia.read_bytes()
    assert (await call("factory_status", project=slug))["tasks"][0]["status"] == "running"
    assert registry.ruta_persistencia.read_bytes() == before
    other = TaskRegistry(proyecto=slug)
    other.agregar(slug, *slugs, modo="auditoria")
    registry.anotar(task.id, artifact_id="preview")
    snapshot = other.snapshot()
    assert len(snapshot) == 2
    assert snapshot[0].status == TaskStatus.RUNNING
    assert snapshot[0].metadata["artifact_id"] == "preview"
