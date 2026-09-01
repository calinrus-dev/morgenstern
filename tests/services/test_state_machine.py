"""Tests de la máquina de estados de vuelo."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from herramientas.services import FlightMode, StateMachine


def test_state_machine_inicia_en_manual() -> None:
    sm = StateMachine()
    assert sm.modo == FlightMode.MANUAL
    assert sm.es(FlightMode.MANUAL)


def test_state_machine_transiciona() -> None:
    sm = StateMachine()
    sm.transicionar(FlightMode.PLANNING)
    assert sm.es(FlightMode.PLANNING)
    sm.transicionar(FlightMode.AUTO_RUNNING)
    assert sm.es(FlightMode.AUTO_RUNNING)


def test_state_machine_persistencia(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from herramientas import paths as paths_mod

    monkeypatch.setattr(paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")

    sm = StateMachine(FlightMode.PLANNING, proyecto="test_ip")
    sm.transicionar(FlightMode.AUTO_RUNNING)
    assert paths_mod.ruta_estado_vuelo("test_ip").exists()

    sm2 = StateMachine(proyecto="test_ip")
    # Nunca reanudar AUTO_RUNNING tras reinicio.
    assert sm2.modo == FlightMode.AUTO_HALTED
    assert sm2.razon_halt == "reinicio"


def test_state_machine_guarda_modo_no_auto(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from herramientas import paths as paths_mod

    monkeypatch.setattr(paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")

    sm = StateMachine(FlightMode.PLANNING, proyecto="test_ip")
    assert sm.modo == FlightMode.PLANNING

    sm2 = StateMachine(proyecto="test_ip")
    assert sm2.modo == FlightMode.PLANNING


def test_state_machine_fallos_consecutivos_alcanzan_halt() -> None:
    sm = StateMachine(FlightMode.AUTO_RUNNING)
    for _ in range(StateMachine.MAX_FALLOS_AUTOVALIDACION):
        sm.registrar_fallo_autovalidacion()
    assert sm.modo == FlightMode.AUTO_HALTED


def test_state_machine_resuming_starts_running(tmp_path, monkeypatch):
    """AUTO_RESUMING persiste como AUTO_RUNNING inmediatamente."""
    from herramientas import paths as paths_mod

    monkeypatch.setattr(paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")

    sm = StateMachine(FlightMode.AUTO_RESUMING, proyecto="demo")

    assert sm.modo_actual == FlightMode.AUTO_RUNNING

    ruta_estado = paths_mod.ruta_estado_vuelo("demo")
    assert ruta_estado.exists()
    data = json.loads(ruta_estado.read_text(encoding="utf-8"))
    assert data["modo"] == "AUTO_RUNNING"
