"""Tests para ExplorerManager."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from herramientas.tui.explorer_manager import ExplorerManager


def _make_tree_node(label_text: str, children: list[Any] | None = None) -> Any:
    label = SimpleNamespace(plain=label_text)
    nodo = SimpleNamespace(
        label=label,
        children=children or [],
        expanded=False,
        selected=False,
    )
    return nodo


class MockApp:
    """Mock mínimo de MorgensternTUI para ExplorerManager."""

    def __init__(self) -> None:
        self.cargado = False
        self.tree = _make_tree_node(
            "Proyectos",
            [
                _make_tree_node(
                    "demo",
                    [_make_tree_node("001_cap")],
                ),
            ],
        )

    def query_one(self, selector: str, _type: Any = None) -> Any:
        if selector == "#explorador":
            return FakeExplorerPanel(self)
        return SimpleNamespace()


class FakeExplorerPanel:
    """Panel explorador de juguete."""

    def __init__(self, app: MockApp) -> None:
        self._app = app

    def cargar(self) -> None:
        self._app.cargado = True


@pytest.fixture
def mock_app() -> MockApp:
    return MockApp()


@pytest.fixture
def manager(mock_app: MockApp) -> ExplorerManager:
    return ExplorerManager(mock_app)


def test_cargar_explorador_delega_en_panel(manager: ExplorerManager, mock_app: MockApp) -> None:
    manager._cargar_explorador()
    assert mock_app.cargado is True


def test_walk_tree_recorre_recursivamente(manager: ExplorerManager, mock_app: MockApp) -> None:
    nodos: list[Any] = manager._walk_tree(mock_app.tree)
    labels = [n.label.plain for n in nodos]
    assert labels == ["Proyectos", "demo", "001_cap"]


def test_walk_tree_hoja(manager: ExplorerManager) -> None:
    hoja = _make_tree_node("hoja")
    nodos: list[Any] = manager._walk_tree(hoja)
    assert len(nodos) == 1
    assert nodos[0].label.plain == "hoja"
