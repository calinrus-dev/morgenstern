"""Tests para los menús flotantes del CLI."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from herramientas import paths as paths_mod
from herramientas.cli_app.menus import (
    CommandPalette,
    CreateMenu,
    ProjectMenu,
    SessionMenu,
    _MenuList,
)


class FakeSession:
    def __init__(self, *, project: str | None = None, node: Any = None) -> None:
        self.active_project = project
        self.active_node = node
        self.chat_session = "default"
        self.chat_history: list[dict[str, str]] = []

    def set_active_project(self, key: str) -> None:
        self.active_project = key

    def set_chat_session(self, sesion: str) -> None:
        if not sesion or "/" in sesion or "\\" in sesion:
            raise ValueError("nombre de sesión inválido")
        self.chat_session = sesion

    def load_chat(self, key: str) -> list[dict[str, str]]:
        return []


class FakeView:
    def __init__(self) -> None:
        self.notifications: list[tuple[str, str]] = []

    def notify(self, mensaje: str, *, severity: str = "info") -> None:
        self.notifications.append((mensaje, severity))


class TestMenuList:
    def test_move_y_select(self) -> None:
        selected: list[str] = []
        menu = _MenuList([("a", "desc a"), ("b", "desc b")], lambda k: selected.append(k))
        menu._move(1)
        assert menu.selected == 1
        menu._select()
        assert selected == ["b"]

    def test_move_vacio_no_falla(self) -> None:
        menu = _MenuList([], lambda k: None)
        menu._move(1)
        assert menu.selected == 0

    def test_get_text_formatea_seleccion(self) -> None:
        menu = _MenuList([("a", "desc a")], lambda k: None)
        menu.selected = 0
        html = menu._get_text()
        assert "a" in str(html)

    def test_get_text_desc_vacia(self) -> None:
        menu = _MenuList([("a", "")], lambda k: None)
        menu.selected = 1  # fuera de rango para cubrir modulo no aplica
        menu.selected = 0
        html = menu._get_text()
        assert "a" in str(html)
        assert "—" not in str(html)


class TestCommandPalette:
    def test_visible_proyecto(self) -> None:
        session = FakeSession(project="demo")
        view = FakeView()
        palette = CommandPalette(session, view, close=lambda: None)
        assert palette._visible(SimpleNamespace(requires="proyecto")) is True
        assert palette._visible(SimpleNamespace(requires="capitulo")) is False

    def test_visible_capitulo(self) -> None:
        node = SimpleNamespace(proyecto="demo", arco="001_arc", capitulo="001_cap")
        session = FakeSession(project="demo", node=node)
        view = FakeView()
        palette = CommandPalette(session, view, close=lambda: None)
        assert palette._visible(SimpleNamespace(requires="capitulo")) is True

    def test_on_filter(self) -> None:
        session = FakeSession(project="demo")
        view = FakeView()
        palette = CommandPalette(session, view, close=lambda: None)
        palette._filter_buffer.text = "help"
        palette._on_filter(palette._filter_buffer)
        assert any(name == "help" for name, _ in palette._filtered)

    def test_execute_inserta_comando_en_input(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from prompt_toolkit.buffer import Buffer

        import herramientas.cli_app.menus as menus_mod

        buffer = Buffer()
        monkeypatch.setattr(
            menus_mod, "get_app", lambda: SimpleNamespace(current_buffer=buffer)
        )
        session = FakeSession(project="demo")
        view = FakeView()
        palette = CommandPalette(session, view, close=lambda: None)
        palette._execute("help")
        assert buffer.text == "/help "
        assert buffer.cursor_position == len("/help ")

    def test_execute_fallback_notifica(self, monkeypatch: pytest.MonkeyPatch) -> None:
        import herramientas.cli_app.menus as menus_mod

        def _sin_app() -> Any:
            raise RuntimeError("sin app")

        monkeypatch.setattr(menus_mod, "get_app", _sin_app)
        session = FakeSession(project="demo")
        view = FakeView()
        palette = CommandPalette(session, view, close=lambda: None)
        palette._execute("help")
        assert any("/help" in n for n, _ in view.notifications)

    def test_on_filter_sin_resultados(self) -> None:
        session = FakeSession(project="demo")
        view = FakeView()
        palette = CommandPalette(session, view, close=lambda: None)
        palette._filter_buffer.text = "xyz_no_existe"
        palette._on_filter(palette._filter_buffer)
        assert palette._filtered == []


class TestProjectMenu:
    def test_selecciona_proyecto(self, tmp_path: Any, monkeypatch: pytest.MonkeyPatch) -> None:
        (tmp_path / "proyectos").mkdir()
        (tmp_path / "proyectos" / "demo").mkdir()
        monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
        session = FakeSession()
        view = FakeView()
        menu = ProjectMenu(session, view, close=lambda: None)
        menu._select("demo")
        assert session.active_project == "demo"

    def test_nuevo_proyecto_notifica(self, tmp_path: Any, monkeypatch: pytest.MonkeyPatch) -> None:
        (tmp_path / "proyectos").mkdir()
        monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
        session = FakeSession()
        view = FakeView()
        menu = ProjectMenu(session, view, close=lambda: None)
        menu._select("__nuevo__")
        assert any("/init" in n for n, _ in view.notifications)


class TestSessionMenu:
    def test_carga_sesiones(self, tmp_path: Any) -> None:
        chat_dir = tmp_path / "chat"
        chats_dir = chat_dir / ".agentes" / "chats"
        chats_dir.mkdir(parents=True)
        (chats_dir / "extra.json").write_text("[]")
        node = SimpleNamespace(ruta=chat_dir)
        session = FakeSession(node=node)
        view = FakeView()
        menu = SessionMenu(session, view, close=lambda: None)
        items = [k for k, _ in menu._list.items]
        assert "default" in items
        assert "extra" in items

    def test_selecciona_sesion(self) -> None:
        session = FakeSession()
        view = FakeView()
        menu = SessionMenu(session, view, close=lambda: None)
        menu._select("extra")
        assert session.chat_session == "extra"

    def test_selecciona_nueva_sesion(self) -> None:
        session = FakeSession()
        view = FakeView()
        menu = SessionMenu(session, view, close=lambda: None)
        menu._select("__nueva__")
        assert any("/sesiones" in n for n, _ in view.notifications)

    def test_selecciona_sesion_refresca_vista(self) -> None:
        class FakeViewConRender(FakeView):
            def __init__(self) -> None:
                super().__init__()
                self.rendered: list[list[dict[str, str]]] = []

            def render_historial_chat(self, history: list[dict[str, str]]) -> None:
                self.rendered.append(history)

        session = FakeSession()
        view = FakeViewConRender()
        menu = SessionMenu(session, view, close=lambda: None)
        menu._select("extra")
        assert session.chat_session == "extra"
        assert view.rendered == [[]]

    def test_selecciona_sesion_invalida_notifica(self) -> None:
        session = FakeSession()
        view = FakeView()
        menu = SessionMenu(session, view, close=lambda: None)
        menu._select("mala/nombre")
        assert session.chat_session == "default"
        assert any(sev == "error" for _, sev in view.notifications)


class TestCreateMenu:
    def test_items_y_seleccion(self) -> None:
        session = FakeSession()
        view = FakeView()
        menu = CreateMenu(session, view, close=lambda: None)
        assert any(k == "proyecto" for k, _ in menu._list.items)
        menu._select("proyecto")
        assert view.notifications
