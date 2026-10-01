"""Tests para el gestor de locks por proyecto."""

from __future__ import annotations

import os
import sys
import types
from unittest.mock import MagicMock

import pytest

from herramientas.services import ProjectLock, ProjectLockError, lock_proyecto


@pytest.fixture
def lock_path(tmp_path):
    return tmp_path / ".agentes" / ".morgenstern.lock"


def test_project_lock_acquire_and_release(lock_path):
    lock = ProjectLock("demo", timeout=1.0, lock_path=lock_path)
    with lock.acquire() as acquired:
        assert acquired is lock
    assert not lock._lock.is_locked


@pytest.mark.asyncio
async def test_project_lock_async_acquire_and_release(lock_path):
    lock = ProjectLock("demo", timeout=1.0, lock_path=lock_path)
    async with lock.aacquire() as acquired:
        assert acquired is lock
    assert not lock._lock.is_locked


def test_project_lock_blocks_concurrent_access(lock_path):
    lock1 = ProjectLock("demo", timeout=0.1, lock_path=lock_path)
    lock2 = ProjectLock("demo", timeout=0.1, lock_path=lock_path)
    with lock1.acquire(), pytest.raises(ProjectLockError), lock2.acquire():
        pass


@pytest.mark.asyncio
async def test_project_lock_async_blocks_concurrent_access(lock_path):
    lock1 = ProjectLock("demo", timeout=0.1, lock_path=lock_path)
    lock2 = ProjectLock("demo", timeout=0.1, lock_path=lock_path)
    async with lock1.aacquire():
        with pytest.raises(ProjectLockError):
            async with lock2.aacquire():
                pass


def test_task_registry_uses_lock(tmp_path, monkeypatch):
    from herramientas import paths as paths_mod
    from herramientas.services import TaskRegistry

    monkeypatch.setattr(paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
    registry = TaskRegistry(proyecto="demo")
    tarea = registry.agregar("demo", "acto_1", "01", modo="escritura")
    assert tarea.id in registry.tareas
    agentes_dir = tmp_path / "proyectos" / "demo" / ".agentes"
    assert agentes_dir.exists()


def test_state_machine_uses_lock(tmp_path, monkeypatch):
    from herramientas import paths as paths_mod
    from herramientas.services import FlightMode, StateMachine

    monkeypatch.setattr(paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
    sm = StateMachine(FlightMode.MANUAL, proyecto="demo")
    sm.transicionar(FlightMode.PLANNING)
    agentes_dir = tmp_path / "proyectos" / "demo" / ".agentes"
    assert agentes_dir.exists()


def test_manifest_manager_uses_lock(tmp_path, monkeypatch):
    from herramientas import paths as paths_mod
    from herramientas.services import DistributionManifest, ManifestManager

    monkeypatch.setattr(paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
    manager = ManifestManager("demo")
    manifest = DistributionManifest(hash_por_nivel={"a": "b"})
    manager.guardar(manifest)
    agentes_dir = tmp_path / "proyectos" / "demo" / ".agentes"
    assert agentes_dir.exists()


def test_lock_proyecto_existe(lock_path):
    lock = lock_proyecto("demo", timeout=1.0)
    assert isinstance(lock, ProjectLock)


def test_lock_escribe_y_limpia_meta(lock_path):
    lock = ProjectLock("demo", timeout=1.0, lock_path=lock_path)
    with lock.acquire(task_id="t_123"):
        assert lock._meta_path.exists()
        meta = lock._leer_meta()
        assert meta is not None
        assert meta.task_id == "t_123"
    assert not lock._meta_path.exists()


def test_lock_recupera_lock_huerfano(lock_path, monkeypatch):
    lock1 = ProjectLock("demo", timeout=0.1, lock_path=lock_path)
    lock1._ensure_dir()
    lock1.lock_path.touch()
    meta_path = lock1._meta_path
    meta_path.write_text(
        '{"pid": 999999, "created_at": "2024-01-01T00:00:00+00:00", "task_id": "t_old"}',
        encoding="utf-8",
    )

    def _pid_muerto(pid):
        return False

    monkeypatch.setattr(ProjectLock, "_pid_vivo", staticmethod(_pid_muerto))

    lock2 = ProjectLock("demo", timeout=0.5, lock_path=lock_path)
    with lock2.acquire(task_id="t_new"):
        meta = lock2._leer_meta()
        assert meta is not None
        assert meta.task_id == "t_new"


def test_lock_no_limpia_lock_de_proceso_vivo(lock_path):
    lock1 = ProjectLock("demo", timeout=0.1, lock_path=lock_path)
    lock2 = ProjectLock("demo", timeout=0.1, lock_path=lock_path)
    with lock1.acquire():
        meta = lock1._leer_meta()
        assert meta is not None
        assert meta.pid == __import__("os").getpid()
        with pytest.raises(ProjectLockError), lock2.acquire():
            pass


def test_pid_vivo_rechaza_pids_no_positivos():
    assert ProjectLock._pid_vivo(0) is False
    assert ProjectLock._pid_vivo(-42) is False


def test_pid_vivo_posix_usa_os_kill(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    kill_mock = MagicMock(return_value=None)
    monkeypatch.setattr(os, "kill", kill_mock)
    assert ProjectLock._pid_vivo(1234) is True
    kill_mock.assert_called_once_with(1234, 0)


def test_pid_vivo_posix_devuelve_false_si_os_kill_falla(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    kill_mock = MagicMock(side_effect=OSError("no such process"))
    monkeypatch.setattr(os, "kill", kill_mock)
    assert ProjectLock._pid_vivo(1234) is False


def _fake_ctypes_windows(monkeypatch) -> MagicMock:
    """Inyecta un ctypes falso y simula la plataforma Windows."""
    kernel32 = MagicMock()
    fake_ctypes = types.ModuleType("ctypes")
    fake_ctypes.WinDLL = MagicMock(return_value=kernel32)
    fake_ctypes.c_uint32 = object()
    fake_ctypes.c_int = object()
    fake_ctypes.c_void_p = object()
    monkeypatch.setitem(sys.modules, "ctypes", fake_ctypes)
    monkeypatch.setattr(sys, "platform", "win32")
    return kernel32


def test_pid_vivo_windows_usa_openprocess_y_nunca_os_kill(monkeypatch):
    kernel32 = _fake_ctypes_windows(monkeypatch)
    kill_mock = MagicMock()
    monkeypatch.setattr(os, "kill", kill_mock)

    kernel32.OpenProcess.return_value = 1234
    assert ProjectLock._pid_vivo(5678) is True
    kernel32.OpenProcess.assert_called_once_with(0x1000, False, 5678)
    kernel32.CloseHandle.assert_called_once_with(1234)
    kill_mock.assert_not_called()


def test_pid_vivo_windows_proceso_inexistente(monkeypatch):
    kernel32 = _fake_ctypes_windows(monkeypatch)
    kill_mock = MagicMock()
    monkeypatch.setattr(os, "kill", kill_mock)

    kernel32.OpenProcess.return_value = 0
    assert ProjectLock._pid_vivo(999999) is False
    kernel32.CloseHandle.assert_not_called()
    kill_mock.assert_not_called()


def test_pid_vivo_windows_devuelve_false_ante_error_de_api(monkeypatch):
    kernel32 = _fake_ctypes_windows(monkeypatch)
    kernel32.OpenProcess.side_effect = OSError("API rota")
    assert ProjectLock._pid_vivo(1234) is False
