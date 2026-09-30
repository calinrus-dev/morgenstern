"""Tests para MorgenSession."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import pytest

from herramientas import paths as paths_mod
from herramientas.cli_app.session import MorgenSession
from herramientas.services import FlightMode, GitCheckpointError


class MockLLMClient:
    def __init__(self) -> None:
        self.proveedor = "mock"
        self.model = "mock-model"


@pytest.fixture
def session_sin_llm(monkeypatch: Any) -> MorgenSession:
    with (
        patch(
            "herramientas.services.session_state.crear_cliente_llm",
            return_value=MockLLMClient(),
        ),
        patch("herramientas.services.session_state.ContextShield") as mock_shield,
    ):
        mock_shield.return_value.umbral = 100000
        mock_shield.return_value.tokens_usados.return_value = 42
        session = MorgenSession()
    return session


@pytest.fixture
def tmp_paths(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
    return tmp_path


def test_session_estado_inicial(session_sin_llm: MorgenSession) -> None:
    assert session_sin_llm.active_project is None
    assert session_sin_llm.active_node is None
    assert session_sin_llm.chat_session == "default"
    assert session_sin_llm.chat_history == []
    assert session_sin_llm.state_machine.modo == FlightMode.MANUAL


def test_detectar_proyecto_desde_cwd_obra(
    tmp_path: Path, monkeypatch: Any, session_sin_llm: MorgenSession
) -> None:
    proyecto = tmp_path / "proyectos" / "demo"
    proyecto.mkdir(parents=True)
    monkeypatch.chdir(proyecto)
    monkeypatch.setattr(
        "herramientas.services.session_state.paths_mod.PROYECTOS_DIR", tmp_path / "proyectos"
    )
    session_sin_llm.detect_project_from_cwd()
    assert session_sin_llm.active_project == "demo"
    assert session_sin_llm.active_node is not None
    assert session_sin_llm.active_node.tipo == "obra"


def test_detectar_proyecto_desde_cwd_capitulo(
    tmp_path: Path, monkeypatch: Any, session_sin_llm: MorgenSession
) -> None:
    cap = tmp_path / "proyectos" / "demo" / "arcos" / "001_arco" / "capitulos" / "001_cap"
    cap.mkdir(parents=True)
    monkeypatch.chdir(cap)
    monkeypatch.setattr(
        "herramientas.services.session_state.paths_mod.PROYECTOS_DIR", tmp_path / "proyectos"
    )
    session_sin_llm.detect_project_from_cwd()
    assert session_sin_llm.active_project == "demo"
    assert session_sin_llm.active_node is not None
    assert session_sin_llm.active_node.tipo == "capitulo"
    assert session_sin_llm.active_node.arco == "001_arco"
    assert session_sin_llm.active_node.capitulo == "001_cap"


def test_set_active_project_crea_state_machine(
    session_sin_llm: MorgenSession, tmp_path: Path, monkeypatch: Any
) -> None:
    monkeypatch.setattr(
        "herramientas.services.session_state.paths_mod.PROYECTOS_DIR", tmp_path / "proyectos"
    )
    (tmp_path / "proyectos" / "demo").mkdir(parents=True)
    with patch("herramientas.services.session_state.GitCheckpointService"):
        session_sin_llm.set_active_project("demo")
    assert session_sin_llm.active_project == "demo"
    assert session_sin_llm.state_machine._proyecto == "demo"


def test_change_llm(session_sin_llm: MorgenSession) -> None:
    with (
        patch(
            "herramientas.services.session_state.crear_cliente_llm",
            return_value=MockLLMClient(),
        ),
        patch("herramientas.services.session_state.ContextShield") as mock_shield,
    ):
        mock_shield.return_value.umbral = 100000
        session_sin_llm.change_llm("kimi", "kimi-k2.5")
    assert session_sin_llm.llm_client is not None
    assert session_sin_llm.llm_client.proveedor == "mock"


def test_save_load_chat(session_sin_llm: MorgenSession, tmp_path: Path, monkeypatch: Any) -> None:
    cap = tmp_path / "proyectos" / "demo" / "arcos" / "001_arco" / "capitulos" / "001_cap"
    cap.mkdir(parents=True)
    session_sin_llm.set_active_node(
        SimpleNamespace(
            tipo="capitulo",
            proyecto="demo",
            arco="001_arco",
            capitulo="001_cap",
            ruta=cap,
        )
    )
    session_sin_llm.chat_history = [{"rol": "user", "mensaje": "hola"}]
    session_sin_llm.save_chat()
    session_sin_llm.chat_history.clear()
    cargado = session_sin_llm.load_chat()
    assert any(e["mensaje"] == "hola" for e in cargado)


class TestSessionInit:
    def test_init_con_llm(self, tmp_paths: Path) -> None:
        fake_client = SimpleNamespace(proveedor="mock", model="mock")
        with patch(
            "herramientas.services.session_state.crear_cliente_llm", return_value=fake_client
        ) as mock_crear:
            session = MorgenSession(llm_provider="mock", llm_model="m")
        assert session.llm_client is fake_client
        mock_crear.assert_called_once()

    def test_init_falla_llm(self, tmp_paths: Path) -> None:
        with patch(
            "herramientas.services.session_state.crear_cliente_llm",
            side_effect=RuntimeError("boom"),
        ):
            session = MorgenSession()
        assert session.llm_client is None
        assert session.context_shield is not None


class TestDetectProject:
    def test_detect_project_capitulo(
        self, tmp_paths: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        base = tmp_paths / "proyectos" / "demo"
        cap_dir = base / "arcos" / "001_arc" / "capitulos" / "001_cap"
        cap_dir.mkdir(parents=True)
        monkeypatch.setattr(Path, "cwd", classmethod(lambda cls: cap_dir))
        with patch("herramientas.services.session_state.crear_cliente_llm", return_value=None):
            session = MorgenSession()
        assert session.active_project == "demo"
        assert session.active_node is not None
        assert session.active_node.tipo == "capitulo"

    def test_detect_project_fuera(self, tmp_paths: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(Path, "cwd", classmethod(lambda cls: tmp_paths))
        with patch("herramientas.services.session_state.crear_cliente_llm", return_value=None):
            session = MorgenSession()
        assert session.active_project is None


class TestSetActive:
    def test_set_active_project(self, tmp_paths: Path) -> None:
        with (
            patch("herramientas.services.session_state.crear_cliente_llm", return_value=None),
            patch("herramientas.services.session_state.GitCheckpointService"),
        ):
            session = MorgenSession()
            session.set_active_project("demo")
        assert session.active_project == "demo"
        assert session.state_machine._proyecto == "demo"

    def test_set_active_node(self, tmp_paths: Path) -> None:
        with (
            patch("herramientas.services.session_state.crear_cliente_llm", return_value=None),
            patch("herramientas.services.session_state.GitCheckpointService"),
        ):
            session = MorgenSession()
            nodo = SimpleNamespace(
                tipo="capitulo", proyecto="demo", arco="001_arc", capitulo="001_cap"
            )
            session.set_active_node(nodo)
        assert session.active_project == "demo"
        assert session.active_node is nodo

    def test_sync_no_cambia(self, tmp_paths: Path) -> None:
        with (
            patch("herramientas.services.session_state.crear_cliente_llm", return_value=None),
            patch("herramientas.services.session_state.GitCheckpointService"),
        ):
            session = MorgenSession()
            session.set_active_project("demo")
            sm = session.state_machine
            session.set_active_project("demo")
        assert session.state_machine is sm


class TestChat:
    def test_ruta_chat_none_sin_nodo(self, tmp_paths: Path) -> None:
        with patch("herramientas.services.session_state.crear_cliente_llm", return_value=None):
            session = MorgenSession()
        assert session._ruta_chat_persistente() is None

    def test_load_chat_inexistente(self, tmp_paths: Path) -> None:
        with patch("herramientas.services.session_state.crear_cliente_llm", return_value=None):
            session = MorgenSession()
        session.active_node = SimpleNamespace(
            tipo="capitulo", proyecto="demo", arco="001_arc", capitulo="001_cap"
        )
        assert session.load_chat() == []

    def test_load_chat_corrupto(self, tmp_paths: Path) -> None:
        with patch("herramientas.services.session_state.crear_cliente_llm", return_value=None):
            session = MorgenSession()
        session.active_node = SimpleNamespace(
            tipo="capitulo", proyecto="demo", arco="001_arc", capitulo="001_cap"
        )
        ruta = session._ruta_chat_persistente()
        assert ruta is not None
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text("no json", encoding="utf-8")
        assert session.load_chat() == []

    def test_save_chat(self, tmp_paths: Path) -> None:
        with patch("herramientas.services.session_state.crear_cliente_llm", return_value=None):
            session = MorgenSession()
        session.active_node = SimpleNamespace(
            tipo="capitulo", proyecto="demo", arco="001_arc", capitulo="001_cap"
        )
        session.chat_history = [{"role": "user", "content": "hola"}]
        session.save_chat()
        ruta = session._ruta_chat_persistente()
        assert ruta is not None
        assert ruta.exists()

    def test_ruta_chat_sesion_no_default(self, tmp_paths: Path) -> None:
        with patch("herramientas.services.session_state.crear_cliente_llm", return_value=None):
            session = MorgenSession()
        session.active_node = SimpleNamespace(
            tipo="capitulo", proyecto="demo", arco="001_arc", capitulo="001_cap"
        )
        ruta = session._ruta_chat_persistente("extra")
        assert ruta is not None
        assert ruta.name == "extra.json"

    def test_list_chat_sessions_default_y_extras(self, tmp_paths: Path) -> None:
        with patch("herramientas.services.session_state.crear_cliente_llm", return_value=None):
            session = MorgenSession()
        ruta = tmp_paths / "nodo"
        session.active_node = SimpleNamespace(
            tipo="capitulo",
            proyecto="demo",
            arco="001_arc",
            capitulo="001_cap",
            slugs=["001_arc", "001_cap"],
            ruta=ruta,
        )
        session.save_chat()
        session.chat_session = "brainstorming"
        session.save_chat()
        assert session.list_chat_sessions() == ["default", "brainstorming"]

    def test_set_chat_session_validaciones(self, tmp_paths: Path) -> None:
        with patch("herramientas.services.session_state.crear_cliente_llm", return_value=None):
            session = MorgenSession()
        with pytest.raises(ValueError, match="vacío"):
            session.set_chat_session("")
        with pytest.raises(ValueError, match="separadores"):
            session.set_chat_session("a/b")

    def test_save_load_chat_por_sesion(self, tmp_paths: Path) -> None:
        with patch("herramientas.services.session_state.crear_cliente_llm", return_value=None):
            session = MorgenSession()
        session.active_node = SimpleNamespace(
            tipo="capitulo",
            proyecto="demo",
            arco="001_arc",
            capitulo="001_cap",
            slugs=["001_arc", "001_cap"],
        )
        session.chat_history = [{"role": "user", "content": "hola default"}]
        session.save_chat()
        session.set_chat_session("otra")
        session.chat_history = [{"role": "user", "content": "hola otra"}]
        session.save_chat()

        session.set_chat_session("default")
        assert any(m.get("content") == "hola default" for m in session.load_chat())
        session.set_chat_session("otra")
        assert any(m.get("content") == "hola otra" for m in session.load_chat())

    def test_ensure_checkpoint_error(self, tmp_paths: Path) -> None:
        with (
            patch("herramientas.services.session_state.crear_cliente_llm", return_value=None),
            patch("herramientas.services.session_state.GitCheckpointService") as mock_cls,
        ):
            mock_cls.side_effect = GitCheckpointError("fail")
            session = MorgenSession()
            session.ensure_git_checkpoint("demo")
        assert "demo" in session._proyectos_checkpoint_inicial


class TestChangeLlm:
    def test_change_llm_ok(self, tmp_paths: Path) -> None:
        fake_client = SimpleNamespace(proveedor="kimi", model="k2")
        with patch(
            "herramientas.services.session_state.crear_cliente_llm", return_value=fake_client
        ):
            session = MorgenSession()
            session.change_llm("kimi", "k2")
        assert session.llm_client is fake_client

    def test_change_llm_falla(self, tmp_paths: Path) -> None:
        fake_client = SimpleNamespace(proveedor="kimi", model="k2")
        with (
            patch(
                "herramientas.services.session_state.crear_cliente_llm",
                side_effect=[fake_client, RuntimeError("boom")],
            ),
        ):
            session = MorgenSession()
            with pytest.raises(RuntimeError, match="boom"):
                session.change_llm("x", "y")
        assert session.llm_client is fake_client
