"""Registro de tareas de producción para el modo planificador."""

from __future__ import annotations

import json
import time
import uuid
from pathlib import Path

from herramientas.paths import ruta_tareas
from herramientas.services.models import Task, TaskStatus


class TaskRegistryError(Exception):
    """Error controlado del registro de tareas."""


class TaskRegistry:
    """Gestiona tareas propuestas, aprobadas y ejecutadas."""

    def __init__(
        self,
        ruta_persistencia: Path | None = None,
        *,
        proyecto: str | None = None,
    ) -> None:
        self.tareas: dict[str, Task] = {}
        if ruta_persistencia and proyecto:
            raise TaskRegistryError("Especifica ruta_persistencia o proyecto, no ambos.")
        self.ruta_persistencia: Path | None = (
            ruta_tareas(proyecto) if proyecto else ruta_persistencia
        )

    def agregar(
        self,
        proyecto: str,
        arco: str,
        capitulo: str,
        modo: str,
        descripcion: str = "",
    ) -> Task:
        """Añade una nueva tarea al registro."""
        task_id = f"{proyecto}_{arco}_{capitulo}_{int(time.time())}_{uuid.uuid4().hex[:4]}"
        tarea = Task(
            id=task_id,
            proyecto=proyecto,
            arco=arco,
            capitulo=capitulo,
            modo=modo,
            descripcion=descripcion,
            status=TaskStatus.PENDING,
        )
        self.tareas[task_id] = tarea
        self._guardar()
        return tarea

    def aprobar(self, task_id: str) -> Task:
        return self._cambiar_estado(task_id, TaskStatus.APPROVED)

    def rechazar(self, task_id: str) -> Task:
        return self._cambiar_estado(task_id, TaskStatus.REJECTED)

    def marcar_corriendo(self, task_id: str) -> Task:
        return self._cambiar_estado(task_id, TaskStatus.RUNNING)

    def marcar_completada(self, task_id: str) -> Task:
        return self._cambiar_estado(task_id, TaskStatus.COMPLETED)

    def marcar_fallida(self, task_id: str) -> Task:
        return self._cambiar_estado(task_id, TaskStatus.FAILED)

    def _cambiar_estado(self, task_id: str, status: TaskStatus) -> Task:
        if task_id not in self.tareas:
            raise TaskRegistryError(f"Tarea '{task_id}' no encontrada.")
        self.tareas[task_id].status = status
        self._guardar()
        return self.tareas[task_id]

    def pendientes_aprobadas(self) -> list[Task]:
        """Devuelve tareas aprobadas que aún no han sido ejecutadas."""
        return [t for t in self.tareas.values() if t.status == TaskStatus.APPROVED]

    def obtener_siguiente_tarea_aprobada(self) -> Task | None:
        """Devuelve la primera tarea aprobada disponible o None si la cola está vacía."""
        for tarea in self.tareas.values():
            if tarea.status == TaskStatus.APPROVED:
                return tarea
        return None

    def listar(self) -> list[Task]:
        return list(self.tareas.values())

    def limpiar(self) -> None:
        self.tareas.clear()
        self._guardar()

    def _guardar(self) -> None:
        if not self.ruta_persistencia:
            return
        self.ruta_persistencia.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.ruta_persistencia.with_suffix(".jsonl.tmp")
        with tmp.open("w", encoding="utf-8") as f:
            for tarea in self.tareas.values():
                f.write(json.dumps(tarea.to_dict(), ensure_ascii=False) + "\n")
        tmp.replace(self.ruta_persistencia)

    def cargar(self) -> None:
        if not self.ruta_persistencia or not self.ruta_persistencia.exists():
            return
        self.tareas.clear()
        with self.ruta_persistencia.open("r", encoding="utf-8") as f:
            for linea in f:
                linea = linea.strip()
                if not linea:
                    continue
                try:
                    data = json.loads(linea)
                    tarea = Task.from_dict(data)
                    self.tareas[tarea.id] = tarea
                except (json.JSONDecodeError, KeyError) as exc:
                    raise TaskRegistryError(
                        f"Línea corrupta en {self.ruta_persistencia}: {exc}"
                    ) from exc
        # Las tareas en RUNNING pertenecen a una sesión previa que murió.
        hubo_cambios = False
        for tarea in self.tareas.values():
            if tarea.status == TaskStatus.RUNNING:
                tarea.status = TaskStatus.FAILED
                tarea.metadata["razon_fallo"] = "sesion_interrumpida"
                hubo_cambios = True
        if hubo_cambios:
            self._guardar()
