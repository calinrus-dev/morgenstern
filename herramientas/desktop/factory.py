"""Integración del escritorio con la cola, producción y staging de la factoría."""

from __future__ import annotations

import difflib
import hashlib
import logging
import shutil
from dataclasses import asdict
from pathlib import Path
from typing import Any

from herramientas import paths
from herramientas.services.artifact_service import ArtifactService, ultima_version_texto
from herramientas.services.autopilot_planner import niveles_hoja_sin_texto
from herramientas.services.dashboard_service import DashboardService
from herramientas.services.lock_manager import lock_nivel
from herramientas.services.models import Artifact, TaskStatus
from herramientas.services.task_registry import TaskRegistry
from herramientas.utils.validation import validar_ruta_dentro_de_base, validar_slug

logger = logging.getLogger(__name__)


def _scope(project: str, base: Path, slugs: object) -> tuple[str, ...]:
    if not isinstance(slugs, list) or not slugs or not all(isinstance(s, str) for s in slugs):
        raise ValueError("Selecciona un nivel hoja de la obra")
    result = tuple(validar_slug(s) for s in slugs)
    node = paths.ruta_nivel_hoja(project, *result)
    validar_ruta_dentro_de_base(node, base)
    if not node.is_dir():
        raise ValueError("No existe el nivel seleccionado")
    return result


def _fingerprint(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _artifact(service: ArtifactService, task_id: object, base: Path) -> Artifact:
    if not isinstance(task_id, str):
        raise ValueError("Identificador de artefacto inválido")
    artifact = service.cargar(task_id)
    _scope(service.proyecto, base, list(artifact.slugs))
    validar_ruta_dentro_de_base(artifact.ruta_staging, base / ".agentes" / "staging")
    validar_ruta_dentro_de_base(artifact.ruta_staging / "texto.md", artifact.ruta_staging)
    return artifact


def _status(project: str) -> dict[str, Any]:
    tasks = TaskRegistry(proyecto=project).snapshot()
    artifacts = ArtifactService(project).listar_artefactos()
    dashboard = DashboardService(project)
    return {
        "tasks": [t.to_dict() for t in tasks],
        "artifacts": [a.to_dict() for a in artifacts],
        "costs": asdict(dashboard.resumen_costes()),
        "budget": dashboard.resumen_presupuesto_diario(),
        "summary": dashboard.estado_proyecto(),
    }


async def dispatch_factory(
    action: str, data: dict[str, Any], project: str, base: Path, settings: dict[str, Any]
) -> dict[str, Any]:
    """Expone operaciones explícitas: proponer → aprobar → generar → revisar → aplicar."""
    registry = TaskRegistry(proyecto=project)
    service = ArtifactService(project)
    if action == "factory_status":
        return _status(project)
    if action == "factory_propose":
        goal = data.get("goal", "Redactar un borrador de la obra")
        if not isinstance(goal, str) or not goal.strip() or len(goal) > 8000:
            raise ValueError("Escribe un objetivo de hasta 8 000 caracteres")
        if data.get("slugs"):
            scopes = [_scope(project, base, data["slugs"])]
        else:
            scopes = [slugs for _, slugs in niveles_hoja_sin_texto(project)]
        current = registry.snapshot()
        occupied = {
            t.slugs
            for t in current
            if t.status
            in {
                TaskStatus.PENDING,
                TaskStatus.APPROVED,
                TaskStatus.RUNNING,
            }
        }
        occupied.update(a.slugs for a in service.listar_artefactos())
        for slugs in scopes:
            _scope(project, base, list(slugs))
            if slugs not in occupied:
                registry.agregar(project, *slugs, modo="escritura", descripcion=goal.strip())
                occupied.add(slugs)
        return _status(project)
    if action in {"factory_approve_task", "factory_reject_task", "factory_run"}:
        task_id = data.get("task_id")
        task = next((t for t in registry.snapshot() if t.id == task_id), None)
        if task is None or task.proyecto != project:
            raise ValueError("La tarea no pertenece a esta obra")
        slugs = _scope(project, base, list(task.slugs))
        if action == "factory_approve_task":
            if task.status not in {TaskStatus.PENDING, TaskStatus.FAILED}:
                raise ValueError("La tarea ya no está pendiente de aprobación")
            registry.aprobar(task.id)
            return _status(project)
        if action == "factory_reject_task":
            if task.status not in {TaskStatus.PENDING, TaskStatus.APPROVED, TaskStatus.FAILED}:
                raise ValueError("Esta tarea no puede rechazarse mientras se ejecuta")
            registry.rechazar(task.id)
            return _status(project)
        from herramientas.desktop.metered_client import MeteredClient
        from herramientas.providers import crear_cliente_llm
        from herramientas.services.application_service import ApplicationService

        if task.status != TaskStatus.APPROVED:
            raise ValueError("Aprueba la tarea antes de generar el borrador")
        if task.modo not in {"escritura", "redaccion"}:
            raise ValueError("Este tipo de tarea debe ejecutarse desde el CLI")
        async with lock_nivel(project, *slugs).aacquire(task_id=task.id):
            # Recarga bajo el lock: otro worker podría haber tomado esta tarea.
            latest = next(t for t in registry.snapshot() if t.id == task.id)
            if latest.status != TaskStatus.APPROVED:
                raise ValueError("Otro proceso ya ha tomado esta tarea")
            registry.marcar_corriendo(task.id)
            try:
                async with MeteredClient(
                    project, crear_cliente_llm(settings["provider"], settings["model"] or None)
                ) as client:
                    app = ApplicationService(project, llm_client=client)
                    artifact = await app.generar_borrador(
                        *slugs,
                        negative_constraints=[f"Objetivo del autor: {task.descripcion}"],
                    )
                registry.anotar(task.id, artifact_id=artifact.task_id)
                registry.marcar_completada(task.id)
            except Exception as exc:
                logger.exception("Falló la producción de %s", task.id)
                registry.anotar(task.id, error=str(exc))
                registry.marcar_fallida(task.id)
                raise
        return _status(project)
    if action == "factory_preview":
        artifact = _artifact(service, data.get("task_id"), base)
        text = (artifact.ruta_staging / "texto.md").read_text(encoding="utf-8")
        node = paths.ruta_nivel_hoja(project, *artifact.slugs)
        previous = ultima_version_texto(node)
        before = previous.read_text(encoding="utf-8") if previous else ""
        diff = "".join(
            difflib.unified_diff(
                before.splitlines(keepends=True),
                text.splitlines(keepends=True),
                fromfile=previous.name if previous else "Sin versión previa",
                tofile="Propuesta",
            )
        )
        return {
            **artifact.to_dict(),
            "content": text,
            "diff": diff,
            "revision": _fingerprint(text),
            "baseRevision": _fingerprint(before),
        }
    if action in {"factory_accept", "factory_decline"}:
        artifact = _artifact(service, data.get("task_id"), base)
        with lock_nivel(project, *artifact.slugs).acquire():
            text = (artifact.ruta_staging / "texto.md").read_text(encoding="utf-8")
            if data.get("revision") != _fingerprint(text):
                raise ValueError("La propuesta cambió. Revisa el preview actualizado.")
            if action == "factory_accept":
                previous = ultima_version_texto(paths.ruta_nivel_hoja(project, *artifact.slugs))
                before = previous.read_text(encoding="utf-8") if previous else ""
                if data.get("baseRevision") != _fingerprint(before):
                    raise ValueError(
                        "El manuscrito cambió desde la revisión. Actualiza el preview."
                    )
                output = service.aplicar(artifact.task_id)
                return {"path": output.relative_to(base).as_posix()}
            archive = base / ".agentes" / "memoria" / "desktop_rejected" / artifact.task_id
            shutil.copytree(artifact.ruta_staging, archive)
            service.rechazar(artifact.task_id)
            return {"archived": str(archive)}
    if action == "factory_audit":
        from herramientas.desktop.metered_client import MeteredClient
        from herramientas.providers import crear_cliente_llm
        from herramientas.services.application_service import ApplicationService

        slugs = _scope(project, base, data.get("slugs"))
        async with MeteredClient(
            project, crear_cliente_llm(settings["provider"], settings["model"] or None)
        ) as client:
            report = await ApplicationService(project, llm_client=client).auditar_capitulo(*slugs)
        return {"report": report}
    raise ValueError("Operación de factoría no soportada")


def main() -> None:
    """CLI del módulo usando el protocolo del puente de escritorio."""
    from herramientas.desktop.bridge import main as bridge_main

    bridge_main()


if __name__ == "__main__":
    main()
