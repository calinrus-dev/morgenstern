"""Registro de tareas de producción para el modo planificador."""

from __future__ import annotations

import json
import time
import uuid
from pathlib import Path

from herramientas.paths import ruta_tareas
from herramientas.services.lock_manager import lock_tareas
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
        self._proyecto = proyecto
        self.ruta_persistencia: Path | None = (
            ruta_tareas(proyecto) if proyecto else ruta_persistencia
        )

    def agregar(
        self,
        proyecto: str,
        *slugs: str,
        modo: str,
        descripcion: str = "",
        prioridad: int = 0,
    ) -> Task:
        """Añade una nueva tarea al registro.

        Args:
            proyecto: slug del proyecto.
            *slugs: slugs de los niveles estructurales que identifican la hoja
                (por ejemplo, ``"001_acto_1"``, ``"001_inicio"`` para una novela).
            modo: modo de procesamiento (escritura, reescritura, etc.).
            descripcion: descripción opcional.
            prioridad: prioridad numérica.

        Example:
            >>> registry = TaskRegistry(proyecto="mi_obra")
            >>> registry.agregar("mi_obra", "001_acto_1", "001_inicio", modo="escritura")
        """
        if not slugs:
            raise TaskRegistryError("Se requiere al menos un slug de nivel.")
        task_id = f"{proyecto}_{'_'.join(slugs)}_{int(time.time())}_{uuid.uuid4().hex[:4]}"
        tarea = Task(
            id=task_id,
            proyecto=proyecto,
            slugs=slugs,
            modo=modo,
            descripcion=descripcion,
            status=TaskStatus.PENDING,
            prioridad=prioridad,
        )
        if self._proyecto:
            with lock_tareas(self._proyecto).acquire():
                self._agregar_desprotegido(tarea)
        else:
            self._agregar_desprotegido(tarea)
        return tarea

    def _agregar_desprotegido(self, tarea: Task) -> None:
        # Recarga desde disco antes de mutar para no pisar tareas encoladas
        # por otros procesos (CLI headless vs. TUI) desde la última lectura.
        self._cargar_desprotegido(marcar_interrumpidas=False)
        self.tareas[tarea.id] = tarea
        self._guardar_desprotegido()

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
        if self._proyecto:
            with lock_tareas(self._proyecto).acquire():
                return self._cambiar_estado_desprotegido(task_id, status)
        return self._cambiar_estado_desprotegido(task_id, status)

    def _cambiar_estado_desprotegido(self, task_id: str, status: TaskStatus) -> Task:
        # Recarga desde disco antes de mutar para no pisar cambios de otros
        # procesos. No se marcan las RUNNING como interrumpidas: esta recarga
        # ocurre a mitad de sesión, no al arrancar.
        self._cargar_desprotegido(marcar_interrumpidas=False)
        if task_id not in self.tareas:
            raise TaskRegistryError(f"Tarea '{task_id}' no encontrada.")
        self.tareas[task_id].status = status
        self._guardar_desprotegido()
        return self.tareas[task_id]

    def pendientes_aprobadas(self) -> list[Task]:
        """Devuelve tareas aprobadas que aún no han sido ejecutadas."""
        return [t for t in self.tareas.values() if t.status == TaskStatus.APPROVED]

    def _tareas_ordenadas(self) -> list[Task]:
        return sorted(self.tareas.values(), key=lambda t: (-t.prioridad, t.creada))

    def obtener_siguiente_tarea_aprobada(self) -> Task | None:
        """Devuelve la primera tarea aprobada disponible o None si la cola está vacía."""
        for tarea in self._tareas_ordenadas():
            if tarea.status == TaskStatus.APPROVED:
                return tarea
        return None

    def tomar_siguiente_tarea_aprobada(self) -> Task | None:
        """Atómicamente marca la siguiente tarea aprobada como RUNNING y la devuelve."""
        if self._proyecto:
            with lock_tareas(self._proyecto).acquire():
                return self._tomar_siguiente_tarea_aprobada_desprotegido()
        return self._tomar_siguiente_tarea_aprobada_desprotegido()

    def _tomar_siguiente_tarea_aprobada_desprotegido(self) -> Task | None:
        self._cargar_desprotegido()
        tarea = None
        for candidata in self._tareas_ordenadas():
            if candidata.status == TaskStatus.APPROVED:
                candidata.status = TaskStatus.RUNNING
                tarea = candidata
                break
        if tarea is not None:
            self._guardar_desprotegido()
        return tarea

    def reencolar_fallidas_por_interrupcion(self) -> int:
        """Convierte tareas FAILED por sesión interrumpida en APPROVED."""
        if self._proyecto:
            with lock_tareas(self._proyecto).acquire():
                return self._reencolar_fallidas_desprotegido()
        return self._reencolar_fallidas_desprotegido()

    def _reencolar_fallidas_desprotegido(self) -> int:
        self._cargar_desprotegido()
        reencoladas = 0
        for tarea in self.tareas.values():
            if (
                tarea.status == TaskStatus.FAILED
                and tarea.metadata.get("razon_fallo") == "sesion_interrumpida"
            ):
                tarea.status = TaskStatus.APPROVED
                tarea.metadata.pop("razon_fallo", None)
                reencoladas += 1
        if reencoladas:
            self._guardar_desprotegido()
        return reencoladas

    def listar(self) -> list[Task]:
        return list(self.tareas.values())

    def snapshot(self) -> list[Task]:
        """Lee la cola sin marcar como interrumpidas las tareas de otros procesos."""
        if self._proyecto:
            with lock_tareas(self._proyecto).acquire():
                self._cargar_desprotegido(marcar_interrumpidas=False)
        else:
            self._cargar_desprotegido(marcar_interrumpidas=False)
        return self.listar()

    def anotar(self, task_id: str, **metadata: object) -> Task:
        """Añade diagnóstico o vínculos de artefactos sin pisar cambios concurrentes."""
        if self._proyecto:
            with lock_tareas(self._proyecto).acquire():
                return self._anotar_desprotegido(task_id, metadata)
        return self._anotar_desprotegido(task_id, metadata)

    def _anotar_desprotegido(self, task_id: str, metadata: dict[str, object]) -> Task:
        self._cargar_desprotegido(marcar_interrumpidas=False)
        tarea = self.tareas[task_id]
        tarea.metadata.update(metadata)
        self._guardar_desprotegido()
        return tarea

    def limpiar(self) -> None:
        if self._proyecto:
            with lock_tareas(self._proyecto).acquire():
                self._limpiar_desprotegido()
        else:
            self._limpiar_desprotegido()

    def _limpiar_desprotegido(self) -> None:
        self.tareas.clear()
        self._guardar_desprotegido()

    def _guardar(self) -> None:
        if not self.ruta_persistencia:
            return
        proyecto = getattr(self, "_proyecto", None)
        if proyecto:
            with lock_tareas(proyecto).acquire():
                self._guardar_desprotegido()
        else:
            self._guardar_desprotegido()

    def _guardar_desprotegido(self) -> None:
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
        proyecto = getattr(self, "_proyecto", None)
        if proyecto:
            with lock_tareas(proyecto).acquire():
                self._cargar_desprotegido()
        else:
            self._cargar_desprotegido()

    def _cargar_desprotegido(self, *, marcar_interrumpidas: bool = True) -> None:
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
        if not marcar_interrumpidas:
            return
        # Las tareas en RUNNING pertenecen a una sesión previa que murió.
        hubo_cambios = False
        for tarea in self.tareas.values():
            if tarea.status == TaskStatus.RUNNING:
                tarea.status = TaskStatus.FAILED
                tarea.metadata["razon_fallo"] = "sesion_interrumpida"
                hubo_cambios = True
        if hubo_cambios:
            self._guardar_desprotegido()
