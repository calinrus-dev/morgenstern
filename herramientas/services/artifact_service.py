"""
Servicio de gestión de artefactos en zona de aislamiento (staging).

Todo contenido generado por el agente se escribe primero en staging. Solo
después de aprobación humana se traslada a la ruta definitiva del capítulo.
"""

from __future__ import annotations

import json
import re
import shutil
import time
from pathlib import Path

from herramientas.paths import ruta_capitulo, ruta_snapshot_aplicacion, ruta_staging
from herramientas.services.git_checkpoint import GitCheckpointService
from herramientas.services.models import Artifact
from herramientas.utils.validation import validar_slug


class ArtifactServiceError(Exception):
    """Error controlado del servicio de artefactos."""


def _validar_task_id(task_id: str) -> str:
    return validar_slug(task_id, "task_id")


class ArtifactService:
    """Gestiona el ciclo de vida de artefactos: crear, listar, aplicar, rechazar, modificar."""

    def __init__(self, proyecto: str) -> None:
        self.proyecto = proyecto

    def crear_artefacto(
        self,
        arco: str,
        capitulo: str,
        tipo: str,
        contenido: str,
        *,
        task_id: str | None = None,
        diff: str | None = None,
        coste_usd: float = 0.0,
        tokens_in: int = 0,
        tokens_out: int = 0,
    ) -> Artifact:
        """Crea un artefacto en staging y devuelve su representación."""
        task_id = task_id or self._nuevo_task_id(arco, capitulo)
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
            "arco": arco,
            "capitulo": capitulo,
            "tipo": tipo,
            "coste_usd": coste_usd,
            "tokens_in": tokens_in,
            "tokens_out": tokens_out,
        }
        (ruta / "meta.json").write_text(
            json.dumps(meta, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        return Artifact(
            task_id=task_id,
            proyecto=self.proyecto,
            arco=arco,
            capitulo=capitulo,
            tipo=tipo,
            ruta_staging=ruta,
            ruta_diff=ruta_diff,
            ruta_meta=ruta / "meta.json",
            coste_usd=coste_usd,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
        )

    def listar_artefactos(self) -> list[Artifact]:
        """Devuelve todos los artefactos de staging del proyecto ordenados."""
        base = ruta_staging(self.proyecto)
        if not base.exists():
            return []
        artefactos: list[Artifact] = []
        for ruta in sorted(base.iterdir()):
            if ruta.is_dir() and (ruta / "meta.json").exists():
                artefactos.append(self._cargar_desde_ruta(ruta))
        return artefactos

    def cargar(self, task_id: str) -> Artifact:
        """Carga un artefacto por su task_id."""
        task_id = _validar_task_id(task_id)
        ruta = ruta_staging(self.proyecto, task_id)
        if not ruta.exists():
            raise ArtifactServiceError(f"Artefacto '{task_id}' no encontrado en staging.")
        return self._cargar_desde_ruta(ruta)

    def aplicar(self, task_id: str) -> Path:
        """Mueve el artefacto a la ruta definitiva como nueva versión y limpia staging."""
        task_id = _validar_task_id(task_id)
        artifact = self.cargar(task_id)
        ruta_cap = ruta_capitulo(self.proyecto, artifact.arco, artifact.capitulo)
        ruta_cap.mkdir(parents=True, exist_ok=True)

        # Checkpoint automático antes de modificar el capítulo.
        GitCheckpointService(self.proyecto).checkpoint(
            f"pre-apply {artifact.arco}/{artifact.capitulo} ({artifact.tipo})"
        )

        siguiente = self._siguiente_version(ruta_cap)
        ruta_destino = ruta_cap / f"texto_v{siguiente:03d}.md"
        self._guardar_snapshot(
            task_id=task_id,
            arco=artifact.arco,
            capitulo=artifact.capitulo,
            ruta_destino_anterior=self._ultima_version(ruta_cap),
            ruta_nuevo=artifact.ruta_staging / "texto.md",
            nueva_version=siguiente,
        )
        shutil.copy2(artifact.ruta_staging / "texto.md", ruta_destino)
        shutil.rmtree(artifact.ruta_staging)
        return ruta_destino

    def revertir(self, task_id: str) -> Path:
        """Restaura el estado previo a una aplicación como nueva versión."""
        task_id = _validar_task_id(task_id)
        snapshot_dir = ruta_snapshot_aplicacion(self.proyecto, task_id)
        if not snapshot_dir.exists():
            raise ArtifactServiceError(f"No existe snapshot para '{task_id}'.")
        meta_path = snapshot_dir / "meta.json"
        if not meta_path.exists():
            raise ArtifactServiceError(f"Snapshot corrupto para '{task_id}'.")
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        arco = meta["arco"]
        capitulo = meta["capitulo"]
        ruta_cap = ruta_capitulo(self.proyecto, arco, capitulo)
        ruta_cap.mkdir(parents=True, exist_ok=True)
        previous = snapshot_dir / "previous_texto.md"
        if not previous.exists():
            raise ArtifactServiceError(f"No hay versión anterior para revertir '{task_id}'.")
        siguiente = self._siguiente_version(ruta_cap)
        ruta_destino = ruta_cap / f"texto_v{siguiente:03d}.md"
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
        arco: str,
        capitulo: str,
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
            "arco": arco,
            "capitulo": capitulo,
            "previous_version": previous_version,
            "nueva_version": nueva_version,
            "timestamp": int(time.time()),
        }
        (snapshot_dir / "meta.json").write_text(
            json.dumps(meta, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        return snapshot_dir

    @staticmethod
    def _ultima_version(ruta_cap: Path) -> Path | None:
        versiones = sorted(ruta_cap.glob("texto_v*.md"), reverse=True)
        return versiones[0] if versiones else None

    @staticmethod
    def _nuevo_task_id(arco: str, capitulo: str) -> str:
        return f"{arco}_{capitulo}_{int(time.time())}"

    @staticmethod
    def _siguiente_version(ruta_cap: Path) -> int:
        versiones = sorted(ruta_cap.glob("texto_v*.md"), reverse=True)
        if not versiones:
            return 1
        ultimo = versiones[0].name
        coincidencia = re.search(r"texto_v(\d+)\.md", ultimo)
        if not coincidencia:
            return 1
        return int(coincidencia.group(1)) + 1

    @staticmethod
    def _cargar_desde_ruta(ruta: Path) -> Artifact:
        meta = json.loads((ruta / "meta.json").read_text(encoding="utf-8"))
        ruta_diff = ruta / "diff.md"
        return Artifact(
            task_id=meta["task_id"],
            proyecto=meta["proyecto"],
            arco=meta["arco"],
            capitulo=meta["capitulo"],
            tipo=meta["tipo"],
            ruta_staging=ruta,
            ruta_diff=ruta_diff if ruta_diff.exists() else None,
            ruta_meta=ruta / "meta.json",
            coste_usd=meta.get("coste_usd", 0.0),
            tokens_in=meta.get("tokens_in", 0),
            tokens_out=meta.get("tokens_out", 0),
        )
