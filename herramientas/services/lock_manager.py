"""Gestión de locks por proyecto usando filelock.

Protege los archivos de estado compartidos (tareas, estado de vuelo, manifiesto)
contra condiciones de carrera cuando varios procesos o contenedores acceden al
mismo proyecto.

Cada lock persiste metadatos JSON junto al archivo de lock (``.lock.meta``).
Si un proceso finaliza abruptamente y deja el lock huérfano, el siguiente
adquiriente puede detectar que el PID ya no existe, invalidar el lock y
reintentar una sola vez antes de fallar.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import sys
from contextlib import asynccontextmanager, contextmanager, suppress
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import filelock

from herramientas import paths as paths_mod

DEFAULT_TIMEOUT = float(os.getenv("MORGENSTERN_LOCK_TIMEOUT_SECONDS", "10.0"))

logger = logging.getLogger("morgenstern.lock_manager")

_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


class ProjectLockError(Exception):
    """Error controlado del gestor de locks."""


@dataclass
class LockMetadata:
    """Metadatos almacenados junto a un lock."""

    pid: int
    created_at: str
    task_id: str | None = None


class ProjectLock:
    """Lock a nivel de proyecto para recursos compartidos."""

    def __init__(
        self,
        proyecto: str,
        *,
        timeout: float = DEFAULT_TIMEOUT,
        lock_path: Path | None = None,
    ) -> None:
        self.proyecto = proyecto
        self.timeout = timeout
        self.lock_path = lock_path or self._default_lock_path(proyecto)
        self._lock = filelock.FileLock(str(self.lock_path), timeout=timeout)

    @property
    def _meta_path(self) -> Path:
        return self.lock_path.with_suffix(self.lock_path.suffix + ".meta")

    @staticmethod
    def _default_lock_path(proyecto: str) -> Path:
        return paths_mod.ruta_proyecto(proyecto) / ".agentes" / ".morgenstern.lock"

    def _ensure_dir(self) -> None:
        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        self.lock_path.touch(exist_ok=True)

    @staticmethod
    def _pid_vivo(pid: int) -> bool:
        """Devuelve True si el proceso ``pid`` existe en el sistema operativo.

        En Windows NUNCA se usa ``os.kill(pid, 0)``: CPython lo implementa con
        ``TerminateProcess`` y mataría al proceso consultado. Ante cualquier
        duda se devuelve False (mejor no limpiar un lock que matar un proceso).
        """
        if pid <= 0:
            return False
        # La indirección por variable evita el narrowing de plataforma de mypy
        # (que marcaría el resto como inalcanzable en win32).
        plataforma: str = sys.platform
        if plataforma == "win32":
            return ProjectLock._pid_vivo_windows(pid)
        try:
            os.kill(pid, 0)
        except (OSError, OverflowError):
            return False
        return True

    @staticmethod
    def _pid_vivo_windows(pid: int) -> bool:
        """Comprueba la existencia de ``pid`` con OpenProcess sin perturbarlo."""
        try:
            import ctypes
        except ImportError:
            logger.warning("ctypes no disponible; no se puede verificar el PID %d.", pid)
            return False
        try:
            loader_name = "WinDLL"
            kernel32 = getattr(ctypes, loader_name)("kernel32", use_last_error=True)
            # HANDLE es un puntero; el restype int por defecto lo trunca en Windows de 64 bits.
            kernel32.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
            kernel32.OpenProcess.restype = ctypes.c_void_p
            kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
            kernel32.CloseHandle.restype = ctypes.c_int
            handle = kernel32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
            if not handle:
                return False
            kernel32.CloseHandle(handle)
            return True
        except Exception as exc:
            logger.warning("No se pudo verificar el PID %d en Windows: %s", pid, exc)
            return False

    def _escribir_meta(self, task_id: str | None = None) -> None:
        """Persiste metadatos del lock tras adquirirlo."""
        meta = LockMetadata(
            pid=os.getpid(),
            created_at=datetime.now(UTC).isoformat(),
            task_id=task_id,
        )
        self._meta_path.write_text(
            json.dumps(asdict(meta), ensure_ascii=False),
            encoding="utf-8",
        )

    def _leer_meta(self) -> LockMetadata | None:
        """Lee los metadatos del lock si existen."""
        if not self._meta_path.exists():
            return None
        try:
            data = json.loads(self._meta_path.read_text(encoding="utf-8"))
            return LockMetadata(**data)
        except Exception:
            return None

    def _limpiar_si_huerfano(self) -> bool:
        """Borra lock y metadatos si el PID propietario ya no existe."""
        meta = self._leer_meta()
        if meta is None:
            return False
        if self._pid_vivo(meta.pid):
            return False
        with suppress(OSError):
            self.lock_path.unlink()
        with suppress(OSError):
            self._meta_path.unlink()
        return True

    @contextmanager
    def acquire(self, *, task_id: str | None = None) -> Any:
        """Adquiere el lock de forma síncrona.

        Si el lock está ocupado por un proceso que ya no existe, lo invalida
        y reintenta una única vez.
        """
        self._ensure_dir()
        intentos_reintento = 1
        while True:
            try:
                self._lock.acquire()
                self._escribir_meta(task_id)
                try:
                    yield self
                finally:
                    with suppress(RuntimeError, OSError):
                        self._lock.release()
                    with suppress(OSError):
                        self._meta_path.unlink(missing_ok=True)
                return
            except filelock.Timeout as exc:
                if intentos_reintento > 0 and self._limpiar_si_huerfano():
                    intentos_reintento -= 1
                    self._lock = filelock.FileLock(str(self.lock_path), timeout=self.timeout)
                    continue
                raise ProjectLockError(
                    f"No se pudo adquirir lock para '{self.proyecto}' en {self.timeout}s"
                ) from exc

    @asynccontextmanager
    async def aacquire(self, *, task_id: str | None = None) -> Any:
        """Adquiere el lock de forma asíncrona (en un thread).

        También recupera locks huérfanos detectando el PID del propietario.
        """
        self._ensure_dir()
        intentos_reintento = 1
        while True:
            try:
                await asyncio.to_thread(self._lock.acquire)
                await asyncio.to_thread(self._escribir_meta, task_id)
                try:
                    yield self
                finally:
                    with suppress(RuntimeError, OSError):
                        await asyncio.to_thread(self._lock.release)
                    with suppress(OSError):
                        await asyncio.to_thread(self._meta_path.unlink, missing_ok=True)
                return
            except filelock.Timeout as exc:
                if intentos_reintento > 0:
                    es_huerfano = await asyncio.to_thread(self._limpiar_si_huerfano)
                    if es_huerfano:
                        intentos_reintento -= 1
                        self._lock = filelock.FileLock(str(self.lock_path), timeout=self.timeout)
                        continue
                raise ProjectLockError(
                    f"No se pudo adquirir lock para '{self.proyecto}' en {self.timeout}s"
                ) from exc


def lock_tareas(proyecto: str, timeout: float = DEFAULT_TIMEOUT) -> ProjectLock:
    """Devuelve un lock para el registro de tareas."""
    return ProjectLock(proyecto, timeout=timeout)


def lock_estado_vuelo(proyecto: str, timeout: float = DEFAULT_TIMEOUT) -> ProjectLock:
    """Devuelve un lock para el estado de vuelo."""
    return ProjectLock(proyecto, timeout=timeout)


def lock_manifest(proyecto: str, timeout: float = DEFAULT_TIMEOUT) -> ProjectLock:
    """Devuelve un lock para el manifiesto de distribución."""
    return ProjectLock(proyecto, timeout=timeout)


def lock_proyecto(proyecto: str, timeout: float = DEFAULT_TIMEOUT) -> ProjectLock:
    """Devuelve un lock global de ámbito de proyecto.

    Útil para operaciones que afectan a toda la IP: inicialización,
    exportación completa o limpieza.
    """
    return ProjectLock(proyecto, timeout=timeout)


def lock_nivel(
    proyecto: str,
    *slugs: str,
    timeout: float = DEFAULT_TIMEOUT,
) -> ProjectLock:
    """Devuelve un lock granular para un nivel estructural específico.

    Example:
        >>> lock = lock_nivel("mi_obra", "001_acto_1", "001_inicio")
    """
    if not slugs:
        raise ValueError("Se requiere al menos un slug para lock_nivel")
    lock_path = paths_mod.ruta_proyecto(proyecto) / ".agentes" / "locks" / f"{'_'.join(slugs)}.lock"
    return ProjectLock(proyecto, timeout=timeout, lock_path=lock_path)


def lock_capitulo(
    proyecto: str,
    arco: str,
    capitulo: str,
    timeout: float = DEFAULT_TIMEOUT,
) -> ProjectLock:
    """Devuelve un lock granular para un capítulo específico (wrapper legacy)."""
    return lock_nivel(proyecto, arco, capitulo, timeout=timeout)
