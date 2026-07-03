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
from pathlib import Path

from herramientas import paths as paths_mod


class GitCheckpointError(Exception):
    """Error controlado del servicio de checkpoints Git."""


@dataclass
class CheckpointInfo:
    """Representación de un commit de checkpoint."""

    hash_corto: str
    hash_largo: str
    mensaje: str

    def to_dict(self) -> dict[str, str]:
        return {
            "hash_corto": self.hash_corto,
            "hash_largo": self.hash_largo,
            "mensaje": self.mensaje,
        }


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
        env.setdefault("GIT_CONFIG_GLOBAL", "")
        env.setdefault("GIT_CONFIG_SYSTEM", "")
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

    def listar_checkpoints(self) -> list[dict[str, str]]:
        """Devuelve la lista de commits en formato oneline parseado."""
        self.asegurar_repo()
        result = self._git(["log", "--oneline", "--format=%H %s"], check=False)
        if result.returncode != 0:
            return []
        checkpoints: list[dict[str, str]] = []
        for linea in result.stdout.strip().splitlines():
            match = re.match(r"^([a-f0-9]+)\s+(.+)$", linea)
            if not match:
                continue
            hash_largo = match.group(1)
            mensaje = match.group(2)
            checkpoints.append(
                {
                    "hash_corto": hash_largo[:7],
                    "hash_largo": hash_largo,
                    "mensaje": mensaje,
                }
            )
        return checkpoints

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
