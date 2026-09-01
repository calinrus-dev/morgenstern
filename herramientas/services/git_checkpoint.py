"""
Servicio de checkpoints automáticos con Git para proyectos MORGENSTERN.

Cada proyecto de IP es un repositorio Git independiente. Este servicio se
encarga de inicializarlo si es necesario y de crear commits descriptivos antes
de operaciones destructivas o de aplicación de artefactos.
"""

from __future__ import annotations

import os
import re
import subprocess
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from herramientas import paths as paths_mod


class GitCheckpointError(Exception):
    """Error controlado del servicio de checkpoints Git."""


@dataclass
class CheckpointInfo:
    """Representación de un commit de checkpoint."""

    hash_corto: str
    hash_largo: str
    mensaje: str
    timestamp: datetime | None = None

    def to_dict(self) -> dict[str, str]:
        data = {
            "hash_corto": self.hash_corto,
            "hash_largo": self.hash_largo,
            "mensaje": self.mensaje,
        }
        if self.timestamp is not None:
            data["timestamp"] = self.timestamp.isoformat()
        return data


class GitCheckpointService:
    """Crea y gestiona checkpoints Git dentro de un proyecto."""

    def __init__(self, proyecto: str, ruta_base: Path | None = None) -> None:
        self.proyecto = proyecto
        if ruta_base is None:
            self.ruta_proyecto = paths_mod.PROYECTOS_DIR / proyecto
        else:
            self.ruta_proyecto = ruta_base / "proyectos" / proyecto

    def _git(self, args: list[str], check: bool = True) -> subprocess.CompletedProcess[str]:
        """Ejecuta un comando git en el directorio del proyecto."""
        env = os.environ.copy()
        env.setdefault("GIT_CONFIG_GLOBAL", os.devnull)
        env.setdefault("GIT_CONFIG_SYSTEM", os.devnull)
        result = subprocess.run(
            ["git", *args],
            cwd=self.ruta_proyecto,
            capture_output=True,
            text=True,
            check=False,
            env=env,
        )
        if check and result.returncode != 0:
            raise GitCheckpointError(
                f"git {' '.join(args)} falló: {result.stderr.strip()}"
            )
        return result

    def _configurar_usuario(self) -> None:
        """Asegura un user.name y user.email local para poder commitear."""
        defaults = (
            ("user.name", "MORGENSTERN Agent"),
            ("user.email", "agent@morgenstern.local"),
        )
        for key, valor in defaults:
            result = self._git(["config", "--local", key], check=False)
            if result.returncode != 0 or not result.stdout.strip():
                self._git(["config", "--local", key, valor])

    def asegurar_repo(self) -> None:
        """Inicializa un repositorio Git en el proyecto si no existe."""
        git_dir = self.ruta_proyecto / ".git"
        if not git_dir.exists():
            self._git(["init", "-b", "main"])
        self._configurar_usuario()

    def _hay_cambios(self) -> bool:
        """True si hay cambios pendientes de commit (staged o unstaged)."""
        status = self._git(["status", "--porcelain"], check=False)
        return bool(status.stdout.strip())

    def checkpoint(self, mensaje: str) -> str:
        """Crea un commit con todos los cambios actuales y devuelve el hash corto."""
        self.asegurar_repo()
        if not self._hay_cambios():
            # No hay cambios; devolvemos el HEAD actual.
            result = self._git(["rev-parse", "--short", "HEAD"])
            return result.stdout.strip()
        self._git(["add", "-A"])
        self._git(["commit", "-m", mensaje, "--no-verify"])
        result = self._git(["rev-parse", "--short", "HEAD"])
        return result.stdout.strip()

    def restore(self, hash_commit: str) -> None:
        """Restaura los archivos del proyecto al estado de un checkpoint sin mover HEAD."""
        self.asegurar_repo()
        self._git(["checkout", hash_commit, "--", "."])

    def listar_checkpoints(self) -> list[dict[str, str]]:
        """Devuelve la lista de commits en formato oneline parseado."""
        return [c.to_dict() for c in self.listar_checkpoints_con_fecha()]

    def listar_checkpoints_con_fecha(self) -> list[CheckpointInfo]:
        """Devuelve los commits ordenados de más reciente a más antiguo con fecha."""
        self.asegurar_repo()
        result = self._git(
            ["log", "--format=%H %at %s"],
            check=False,
        )
        if result.returncode != 0:
            return []
        checkpoints: list[CheckpointInfo] = []
        for linea in result.stdout.strip().splitlines():
            match = re.match(r"^([a-f0-9]+)\s+(\d+)\s+(.+)$", linea)
            if not match:
                continue
            hash_largo = match.group(1)
            timestamp = datetime.fromtimestamp(int(match.group(2)), tz=UTC)
            mensaje = match.group(3)
            checkpoints.append(
                CheckpointInfo(
                    hash_corto=hash_largo[:7],
                    hash_largo=hash_largo,
                    mensaje=mensaje,
                    timestamp=timestamp,
                )
            )
        return checkpoints

    def _criterios_retencion(
        self,
        retencion_dias: int | None,
        max_checkpoints: int | None,
    ) -> tuple[int, int]:
        dias = int(
            os.getenv("MORGENSTERN_GC_RETENCION_DIAS", "30")
            if retencion_dias is None
            else retencion_dias
        )
        max_c = int(
            os.getenv("MORGENSTERN_GC_RETENCION_MAX", "20")
            if max_checkpoints is None
            else max_checkpoints
        )
        return dias, max_c

    def _checkpoints_a_mantener(
        self,
        checkpoints: list[CheckpointInfo],
        retencion_dias: int,
        max_checkpoints: int,
    ) -> set[str]:
        """Devuelve los hashes a mantener según días y/o número máximo."""
        mantener: set[str] = set()
        if retencion_dias > 0:
            umbral = datetime.now(UTC) - timedelta(days=retencion_dias)
            for cp in checkpoints:
                if cp.timestamp and cp.timestamp >= umbral:
                    mantener.add(cp.hash_largo)
        if max_checkpoints > 0:
            for cp in checkpoints[:max_checkpoints]:
                mantener.add(cp.hash_largo)
        return mantener

    def gc(
        self,
        *,
        retencion_dias: int | None = None,
        max_checkpoints: int | None = None,
        dry_run: bool = True,
        force: bool = False,
    ) -> dict[str, Any]:
        """Limpia checkpoints antiguos según política de retención.

        Args:
            retencion_dias: conserva commits más recientes que N días.
                0 deshabilita el criterio.
            max_checkpoints: conserva los N commits más recientes.
                0 deshabilita el criterio.
            dry_run: si es ``True`` solo devuelve el preview sin modificar nada.
            force: permite ejecutar con cambios no commiteados (peligroso).

        Returns:
            Diccionario con ``commit_corte``, ``mantenidos`` y ``eliminados``.
        """
        self.asegurar_repo()
        if not force and self._hay_cambios():
            raise GitCheckpointError(
                "Hay cambios no commiteados. Haz commit primero o usa --force."
            )

        checkpoints = self.listar_checkpoints_con_fecha()
        if not checkpoints:
            return {"commit_corte": None, "mantenidos": [], "eliminados": []}

        dias, max_c = self._criterios_retencion(retencion_dias, max_checkpoints)
        if dias <= 0 and max_c <= 0:
            raise GitCheckpointError(
                "Debe configurarse al menos un criterio de retención (días o máximo)."
            )

        mantener_hashes = self._checkpoints_a_mantener(checkpoints, dias, max_c)
        if not mantener_hashes:
            raise GitCheckpointError(
                "La política de retención eliminaría todos los checkpoints."
            )

        # El commit de corte es el más antiguo de los que se mantienen.
        commit_corte = None
        for cp in reversed(checkpoints):
            if cp.hash_largo in mantener_hashes:
                commit_corte = cp.hash_largo
                break

        eliminados = [cp for cp in checkpoints if cp.hash_largo not in mantener_hashes]
        mantenidos = [cp for cp in checkpoints if cp.hash_largo in mantener_hashes]

        if not dry_run:
            if commit_corte is None:
                raise GitCheckpointError("No se encontró commit de corte válido.")
            self._reescribir_historia(commit_corte)
            self._git(["reflog", "expire", "--expire=now", "--all"])
            self._git(["gc", "--prune=now", "--aggressive"])

        return {
            "commit_corte": commit_corte,
            "mantenidos": [c.to_dict() for c in mantenidos],
            "eliminados": [c.to_dict() for c in eliminados],
        }

    def _reescribir_historia(self, commit_corte: str) -> None:
        """Reescribe la historia dejando ``commit_corte`` como commit raíz más antiguo."""
        result = self._git(["log", "-1", "--format=%s", commit_corte], check=False)
        if result.returncode != 0:
            raise GitCheckpointError(f"Commit de corte inválido: {commit_corte}")
        mensaje_corte = result.stdout.strip()

        rama_actual = self._git(
            ["branch", "--show-current"], check=False
        ).stdout.strip()
        if not rama_actual:
            rama_actual = "main"

        # Guardar los hashes posteriores al corte *antes* de mover HEAD.
        posteriores = self._git(
            ["rev-list", f"{commit_corte}..HEAD", "--reverse"],
            check=False,
        )
        hashes_posteriores = [
            h.strip() for h in posteriores.stdout.strip().splitlines() if h.strip()
        ]

        # Crear rama huérfana con el árbol del commit de corte.
        self._git(["checkout", "--orphan", "_morgen_gc_temp", commit_corte])
        self._git(["add", "-A"])
        self._git(["commit", "-m", mensaje_corte, "--no-verify"])

        # Reaplicar los commits posteriores al corte en orden cronológico.
        for hash_post in hashes_posteriores:
            pick = self._git(["cherry-pick", hash_post], check=False)
            if pick.returncode != 0:
                self._git(["cherry-pick", "--abort"], check=False)
                self._git(["checkout", rama_actual], check=False)
                self._git(["branch", "-D", "_morgen_gc_temp"], check=False)
                raise GitCheckpointError(
                    f"No se pudo reescribir la historia ({hash_post}): "
                    f"{pick.stderr.strip()}"
                )

        self._git(["branch", "-f", rama_actual, "_morgen_gc_temp"])
        self._git(["checkout", rama_actual])
        self._git(["branch", "-D", "_morgen_gc_temp"], check=False)

    def restaurar(self, checkpoint_id: str) -> None:
        """Restaura el árbol de trabajo a partir de un commit dado."""
        self.asegurar_repo()
        # Validamos que el id exista.
        result = self._git(["cat-file", "-t", checkpoint_id], check=False)
        if result.returncode != 0 or result.stdout.strip() != "commit":
            raise GitCheckpointError(f"Checkpoint '{checkpoint_id}' no válido.")
        # Preferimos restore si está disponible; fallback a checkout.
        restore = self._git(["restore", "--source", checkpoint_id, "."], check=False)
        if restore.returncode != 0:
            checkout = self._git(["checkout", checkpoint_id, "--", "."], check=False)
            if checkout.returncode != 0:
                raise GitCheckpointError(
                    f"No se pudo restaurar '{checkpoint_id}': {checkout.stderr.strip()}"
                )
