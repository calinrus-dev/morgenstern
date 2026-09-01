"""
Servicio de gestión de artefactos en zona de aislamiento (staging).

Todo contenido generado por el agente se escribe primero en staging. Solo
después de aprobación humana se traslada a la ruta definitiva del capítulo.
"""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import threading
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from herramientas.paths import ruta_nivel_hoja, ruta_snapshot_aplicacion, ruta_staging
from herramientas.services.git_checkpoint import GitCheckpointService
from herramientas.services.lock_manager import lock_nivel
from herramientas.services.models import Artifact
from herramientas.services.telemetry import get_collector
from herramientas.utils.validation import validar_slug

logger = logging.getLogger("morgenstern.artifact_service")


class ArtifactServiceError(Exception):
    """Error controlado del servicio de artefactos."""


def _validar_task_id(task_id: str) -> str:
    return validar_slug(task_id, "task_id")


def _escribir_json_atomico(ruta: Path, data: dict[str, Any]) -> None:
    """Escribe JSON de forma atómica (tmp en el mismo directorio + replace)."""
    tmp = ruta.with_suffix(ruta.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(ruta)


# Locks en memoria por (proyecto, slugs) para serializar `aplicar` entre hilos
# del mismo proceso cuando el filelock ya lo posee otro hilo de este proceso
# (p. ej. el AutopilotWorker, que adquiere `lock_nivel` antes de llamar a
# `aplicar`). Un filelock nuevo sobre el mismo archivo NO es reentrante entre
# instancias (verificado en Windows y POSIX), así que no puede re-adquirirse.
_locks_aplicar: dict[tuple[str, tuple[str, ...]], threading.Lock] = {}
_guardia_locks_aplicar = threading.Lock()


PATRON_VERSION_TEXTO = re.compile(r"^texto_v(\d+)\.md$")


def extraer_numero_version(ruta: Path) -> int | None:
    """Extrae el número de versión de un archivo ``texto_v<N>.md``.

    Las versiones actuales son secuenciales (``texto_v001.md``) pero existen
    versiones legacy generadas con ``time.time_ns()`` (19 dígitos). Ambas se
    consideran válidas y se ordenan por su valor entero.
    """
    coincidencia = PATRON_VERSION_TEXTO.match(ruta.name)
    return int(coincidencia.group(1)) if coincidencia else None


def versiones_texto(ruta_cap: Path) -> list[Path]:
    """Lista las versiones ``texto_v*.md`` ordenadas por número (ascendente).

    Decisión de ordenación: se ordena por el entero extraído del nombre, no
    lexicográficamente. Las versiones legacy con timestamp en nanosegundos
    son enteros muy grandes, por lo que cuentan como las más recientes.
    """
    versiones = [p for p in ruta_cap.glob("texto_v*.md") if extraer_numero_version(p) is not None]
    return sorted(versiones, key=lambda p: (extraer_numero_version(p) or 0, p.name))


def ultima_version_texto(ruta_cap: Path) -> Path | None:
    """Devuelve la versión más reciente (mayor número) o None si no hay."""
    versiones = versiones_texto(ruta_cap)
    return versiones[-1] if versiones else None


def siguiente_version_texto(ruta_cap: Path) -> int:
    """Devuelve el siguiente número de versión secuencial para el nivel hoja.

    Es ``max(versiones) + 1``. Si solo quedan versiones legacy ns, la siguiente
    continúa desde ese valor para preservar el orden monótono por entero.
    """
    ultima = ultima_version_texto(ruta_cap)
    if ultima is None:
        return 1
    numero = extraer_numero_version(ultima)
    return (numero or 0) + 1


class ArtifactService:
    """Gestiona el ciclo de vida de artefactos: crear, listar, aplicar, rechazar, modificar."""

    def __init__(self, proyecto: str) -> None:
        self.proyecto = proyecto

    def crear_artefacto(
        self,
        *slugs: str,
        tipo: str,
        contenido: str,
        task_id: str | None = None,
        diff: str | None = None,
        coste_usd: float = 0.0,
        tokens_in: int = 0,
        tokens_out: int = 0,
        tokens_reasoning: int = 0,
    ) -> Artifact:
        """Crea un artefacto en staging y devuelve su representación.

        Args:
            *slugs: slugs de los niveles estructurales que identifican la hoja
                (por ejemplo, ``"001_acto_1"``, ``"001_inicio"``).
            tipo: tipo de artefacto.
            contenido: texto del artefacto.
            task_id: identificador opcional.
            diff: diff opcional.
            coste_usd: coste estimado.
            tokens_in: tokens de entrada.
            tokens_out: tokens de salida.
            tokens_reasoning: tokens de razonamiento (reasoning_content).

        Example:
            >>> service = ArtifactService("mi_obra")
            >>> service.crear_artefacto(
            ...     "001_acto_1", "001_inicio", tipo="redaccion", contenido="Texto"
            ... )
        """
        if not slugs:
            raise ArtifactServiceError("Se requiere al menos un slug de nivel.")
        for slug in slugs:
            try:
                validar_slug(slug)
            except ValueError as exc:
                raise ArtifactServiceError(f"Slug inválido: {exc}") from exc
        task_id = task_id or self._nuevo_task_id(*slugs)
        ruta = ruta_staging(self.proyecto, task_id)
        ruta.mkdir(parents=True, exist_ok=True)
        (ruta / "texto.md").write_text(contenido, encoding="utf-8")
        ruta_diff: Path | None = None
        if diff:
            ruta_diff = ruta / "diff.md"
            ruta_diff.write_text(diff, encoding="utf-8")
        meta = {
            "task_id": task_id,
            "proyecto": self.proyecto,
            "slugs": list(slugs),
            "arco": slugs[0],
            "capitulo": slugs[-1],
            "tipo": tipo,
            "coste_usd": coste_usd,
            "tokens_in": tokens_in,
            "tokens_out": tokens_out,
            "tokens_reasoning": tokens_reasoning,
        }
        _escribir_json_atomico(ruta / "meta.json", meta)
        return Artifact(
            task_id=task_id,
            proyecto=self.proyecto,
            slugs=slugs,
            tipo=tipo,
            ruta_staging=ruta,
            ruta_diff=ruta_diff,
            ruta_meta=ruta / "meta.json",
            coste_usd=coste_usd,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            tokens_reasoning=tokens_reasoning,
        )

    def listar_artefactos(self) -> list[Artifact]:
        """Devuelve todos los artefactos de staging del proyecto ordenados."""
        base = ruta_staging(self.proyecto)
        if not base.exists():
            return []
        artefactos: list[Artifact] = []
        for ruta in sorted(base.iterdir()):
            if ruta.is_dir() and (ruta / "meta.json").exists():
                artefacto = self._cargar_desde_ruta(ruta)
                if artefacto is not None:
                    artefactos.append(artefacto)
        return artefactos

    def cargar(self, task_id: str) -> Artifact:
        """Carga un artefacto por su task_id."""
        task_id = _validar_task_id(task_id)
        ruta = ruta_staging(self.proyecto, task_id)
        if not ruta.exists():
            raise ArtifactServiceError(f"Artefacto '{task_id}' no encontrado en staging.")
        artifact = self._cargar_desde_ruta(ruta)
        if artifact is None:
            raise ArtifactServiceError(
                f"Artefacto '{task_id}' ilegible en staging (meta.json corrupto)."
            )
        return artifact

    def aplicar(self, task_id: str) -> Path:
        """Mueve el artefacto a la ruta definitiva como nueva versión y limpia staging."""
        task_id = _validar_task_id(task_id)
        artifact = self.cargar(task_id)
        ruta_hoja = ruta_nivel_hoja(self.proyecto, *artifact.slugs)
        ruta_hoja.mkdir(parents=True, exist_ok=True)

        # Checkpoint automático antes de modificar el nivel hoja.
        ruta_display = "/".join(artifact.slugs)
        try:
            GitCheckpointService(self.proyecto).checkpoint(
                f"pre-apply {ruta_display} ({artifact.tipo})"
            )
        except Exception as exc:
            logger.warning(
                "No se pudo crear checkpoint Git para %s: %s",
                ruta_display,
                exc,
            )

        # Sección crítica: cálculo de la siguiente versión + copia del texto.
        # El lock granular por nivel hoja evita que dos procesos (/accept en
        # la TUI y el autopilot) colisionen y pisen la misma ``texto_vNNN.md``.
        with self._seccion_critica_aplicar(artifact.slugs):
            siguiente = self._siguiente_version(ruta_hoja)
            ruta_destino = ruta_hoja / f"texto_v{siguiente:03d}.md"
            self._guardar_snapshot(
                task_id=task_id,
                slugs=artifact.slugs,
                ruta_destino_anterior=self._ultima_version(ruta_hoja),
                ruta_nuevo=artifact.ruta_staging / "texto.md",
                nueva_version=siguiente,
            )
            shutil.copy2(artifact.ruta_staging / "texto.md", ruta_destino)
        shutil.rmtree(artifact.ruta_staging)
        get_collector().record_artifact_applied()
        return ruta_destino

    @contextmanager
    def _seccion_critica_aplicar(self, slugs: tuple[str, ...]) -> Iterator[None]:
        """Serializa la aplicación de artefactos sobre un nivel hoja.

        Adquiere ``lock_nivel`` (el mismo filelock granular que usa el
        autopilot). Como filelock NO es reentrante entre instancias distintas
        del mismo archivo, si este proceso ya posee el lock (metadatos con
        nuestro PID, caso del AutopilotWorker que llama a ``aplicar`` dentro
        de su propio ``lock_nivel``) se omite la re-adquisición del filelock
        y basta el lock en memoria para serializar hilos del proceso.
        """
        clave = (self.proyecto, slugs)
        with _guardia_locks_aplicar:
            lock_hilo = _locks_aplicar.setdefault(clave, threading.Lock())
        with lock_hilo:
            if self._proceso_posee_lock_nivel(slugs):
                yield
            else:
                with lock_nivel(self.proyecto, *slugs).acquire():
                    yield

    def _proceso_posee_lock_nivel(self, slugs: tuple[str, ...]) -> bool:
        """True si este proceso ya posee el filelock del nivel hoja."""
        lock = lock_nivel(self.proyecto, *slugs)
        meta = lock._leer_meta()  # noqa: SLF001 - metadatos del propio lock_manager
        return meta is not None and meta.pid == os.getpid()

    def revertir(self, task_id: str) -> Path:
        """Restaura el estado previo a una aplicación como nueva versión."""
        task_id = _validar_task_id(task_id)
        snapshot_dir = ruta_snapshot_aplicacion(self.proyecto, task_id)
        if not snapshot_dir.exists():
            raise ArtifactServiceError(f"No existe snapshot para '{task_id}'.")
        meta_path = snapshot_dir / "meta.json"
        if not meta_path.exists():
            raise ArtifactServiceError(f"Snapshot corrupto para '{task_id}'.")
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            logger.warning("Snapshot ilegible para '%s': %s", task_id, exc)
            raise ArtifactServiceError(f"Snapshot corrupto para '{task_id}'.") from exc
        slugs = tuple(meta.get("slugs", [meta["arco"], meta["capitulo"]]))
        ruta_hoja = ruta_nivel_hoja(self.proyecto, *slugs)
        ruta_hoja.mkdir(parents=True, exist_ok=True)
        previous = snapshot_dir / "previous_texto.md"
        if not previous.exists():
            raise ArtifactServiceError(f"No hay versión anterior para revertir '{task_id}'.")
        siguiente = self._siguiente_version(ruta_hoja)
        ruta_destino = ruta_hoja / f"texto_v{siguiente:03d}.md"
        shutil.copy2(previous, ruta_destino)
        return ruta_destino

    def rechazar(self, task_id: str) -> None:
        """Elimina el artefacto de staging."""
        artifact = self.cargar(task_id)
        shutil.rmtree(artifact.ruta_staging)

    def modificar(self, task_id: str, feedback: str) -> Path:
        """Guarda feedback en el artefacto para refinamiento posterior."""
        task_id = _validar_task_id(task_id)
        ruta = ruta_staging(self.proyecto, task_id)
        if not ruta.exists():
            raise ArtifactServiceError(f"Artefacto '{task_id}' no encontrado en staging.")
        (ruta / "feedback.md").write_text(feedback, encoding="utf-8")
        return ruta / "feedback.md"

    def _guardar_snapshot(
        self,
        task_id: str,
        slugs: tuple[str, ...],
        ruta_destino_anterior: Path | None,
        ruta_nuevo: Path,
        nueva_version: int,
    ) -> Path:
        """Guarda una copia de seguridad antes de aplicar un artefacto."""
        snapshot_dir = ruta_snapshot_aplicacion(self.proyecto, task_id)
        snapshot_dir.mkdir(parents=True, exist_ok=True)
        if ruta_destino_anterior and ruta_destino_anterior.exists():
            shutil.copy2(ruta_destino_anterior, snapshot_dir / "previous_texto.md")
        shutil.copy2(ruta_nuevo, snapshot_dir / "texto.md")
        previous_version: int | None = None
        if ruta_destino_anterior:
            coincidencia = re.search(r"texto_v(\d+)\.md", ruta_destino_anterior.name)
            if coincidencia:
                previous_version = int(coincidencia.group(1))
        meta = {
            "task_id": task_id,
            "slugs": list(slugs),
            "arco": slugs[0],
            "capitulo": slugs[-1],
            "previous_version": previous_version,
            "nueva_version": nueva_version,
            "timestamp": int(time.time()),
        }
        _escribir_json_atomico(snapshot_dir / "meta.json", meta)
        return snapshot_dir

    @staticmethod
    def _ultima_version(ruta_cap: Path) -> Path | None:
        return ultima_version_texto(ruta_cap)

    @staticmethod
    def _nuevo_task_id(*slugs: str) -> str:
        # Sufijo único para evitar colisiones entre artefactos creados en el
        # mismo segundo sobre el mismo nivel hoja.
        return f"{'_'.join(slugs)}_{int(time.time())}_{uuid.uuid4().hex[:6]}"

    @staticmethod
    def _siguiente_version(ruta_cap: Path) -> int:
        return siguiente_version_texto(ruta_cap)

    @staticmethod
    def _cargar_desde_ruta(ruta: Path) -> Artifact | None:
        """Carga un artefacto desde su carpeta de staging.

        Devuelve ``None`` (logueando un warning) si el ``meta.json`` está
        corrupto o incompleto, para que ``listar_artefactos`` no rompa.
        """
        try:
            meta = json.loads((ruta / "meta.json").read_text(encoding="utf-8"))
            ruta_diff = ruta / "diff.md"
            slugs = (
                tuple(meta["slugs"])
                if "slugs" in meta
                else (meta["arco"], meta["capitulo"])
            )
            return Artifact(
                task_id=meta["task_id"],
                proyecto=meta["proyecto"],
                slugs=slugs,
                tipo=meta["tipo"],
                ruta_staging=ruta,
                ruta_diff=ruta_diff if ruta_diff.exists() else None,
                ruta_meta=ruta / "meta.json",
                coste_usd=meta.get("coste_usd", 0.0),
                tokens_in=meta.get("tokens_in", 0),
                tokens_out=meta.get("tokens_out", 0),
            )
        except (json.JSONDecodeError, KeyError, OSError) as exc:
            logger.warning("Artefacto ilegible en %s (%s); se omite.", ruta, exc)
            return None
