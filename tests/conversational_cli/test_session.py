"""Tests de la sesión conversacional."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

from herramientas.conversational_cli.message_store import Message
from herramientas.conversational_cli.session import ConversationalSession


@pytest.fixture
def session(tmp_path: Path) -> ConversationalSession:
    with (
        patch("herramientas.services.session_state.Path.cwd", return_value=tmp_path),
        patch("herramientas.services.session_state.GitCheckpointService"),
    ):
        return ConversationalSession()


def test_clear_project(session: ConversationalSession) -> None:
    session.set_active_project("demo")
    session.clear_project()
    assert session.project is None
    assert session.morgen_session.active_node is None


def test_set_active_node_root(session: ConversationalSession) -> None:
    session.set_active_project("demo")
    with patch(
        "herramientas.conversational_cli.session.cargar_esquema_proyecto"
    ) as mock_schema:
        mock_schema.return_value.niveles = [
            MagicMock(slug="arco", plural="arcos", plantilla_dir="niveles/arco"),
            MagicMock(slug="capitulo", plural="capitulos", plantilla_dir="niveles/capitulo"),
        ]
        mock_schema.return_value.slug = "novela"
        mock_schema.return_value.ruta_nivel.return_value = MagicMock()
        session.set_active_node(())
    assert session.slugs == ()


def test_set_active_node_too_deep(session: ConversationalSession) -> None:
    session.set_active_project("demo")
    with patch(
        "herramientas.conversational_cli.session.cargar_esquema_proyecto"
    ) as mock_schema:
        mock_schema.return_value.niveles = [
            MagicMock(slug="arco"),
            MagicMock(slug="capitulo"),
        ]
        mock_schema.return_value.slug = "novela"
        with pytest.raises(ValueError, match="solo tiene 2 niveles"):
            session.set_active_node(("a", "b", "c"))


def test_set_active_node_without_project(session: ConversationalSession) -> None:
    with pytest.raises(ValueError, match="No hay proyecto activo"):
        session.set_active_node(("a",))


def test_multi_chat_crear_y_listar(session: ConversationalSession, tmp_path: Path) -> None:
    session.set_active_project("demo")
    with patch(
        "herramientas.conversational_cli.session.cargar_esquema_proyecto"
    ) as mock_schema:
        mock_schema.return_value.niveles = [
            MagicMock(slug="arco", plural="arcos", plantilla_dir="niveles/arco"),
            MagicMock(slug="capitulo", plural="capitulos", plantilla_dir="niveles/capitulo"),
        ]
        mock_schema.return_value.slug = "novela"
        mock_schema.return_value.ruta_nivel.return_value = tmp_path / "nodo"
        session.set_active_node(("001_arco", "001_cap"))

    assert session.list_chat_sessions() == []
    nombre = session.new_chat_session()
    assert nombre.startswith("chat_")
    assert nombre in session.list_chat_sessions()

    nombre2 = session.new_chat_session("plan")
    assert nombre2 == "plan"
    nombre3 = session.new_chat_session("plan")
    assert nombre3 == "plan_1"


def test_multi_chat_switch_guarda_y_carga(session: ConversationalSession, tmp_path: Path) -> None:
    session.set_active_project("demo")
    with patch(
        "herramientas.conversational_cli.session.cargar_esquema_proyecto"
    ) as mock_schema:
        mock_schema.return_value.niveles = [
            MagicMock(slug="arco", plural="arcos", plantilla_dir="niveles/arco"),
            MagicMock(slug="capitulo", plural="capitulos", plantilla_dir="niveles/capitulo"),
        ]
        mock_schema.return_value.slug = "novela"
        mock_schema.return_value.ruta_nivel.return_value = tmp_path / "nodo"
        session.set_active_node(("001_arco", "001_cap"))

    session.store.add_user("mensaje A")
    session.new_chat_session("chat_a")
    session.store.add_user("mensaje B")
    session.switch_chat_session("default")
    assert "mensaje A" in [
        m.content for m in session.store if isinstance(m, Message)
    ]
    session.switch_chat_session("chat_a")
    assert "mensaje B" in [
        m.content for m in session.store if isinstance(m, Message)
    ]


def test_multi_chat_rename_y_delete(session: ConversationalSession, tmp_path: Path) -> None:
    session.set_active_project("demo")
    with patch(
        "herramientas.conversational_cli.session.cargar_esquema_proyecto"
    ) as mock_schema:
        mock_schema.return_value.niveles = [
            MagicMock(slug="arco", plural="arcos", plantilla_dir="niveles/arco"),
            MagicMock(slug="capitulo", plural="capitulos", plantilla_dir="niveles/capitulo"),
        ]
        mock_schema.return_value.slug = "novela"
        mock_schema.return_value.ruta_nivel.return_value = tmp_path / "nodo"
        session.set_active_node(("001_arco", "001_cap"))

    session.new_chat_session("viejo")
    session.rename_chat_session("viejo", "nuevo")
    assert "nuevo" in session.list_chat_sessions()
    assert "viejo" not in session.list_chat_sessions()
    session.delete_chat_session("nuevo")
    assert "nuevo" not in session.list_chat_sessions()
    assert session.morgen_session.chat_session == "default"


# Importar MagicMock localmente para evitar import circular en la firma del fixture.
from unittest.mock import MagicMock  # noqa: E402
