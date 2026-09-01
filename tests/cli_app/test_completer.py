"""Tests para el autocompletado de comandos slash."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from prompt_toolkit.document import Document

from herramientas.cli_app.commands import COMMANDS
from herramientas.cli_app.completer import SlashCommandCompleter


class FakeSession:
    def __init__(self, *, project: str | None = None, node: Any = None) -> None:
        self.active_project = project
        self.active_node = node


def _completions(completer: SlashCommandCompleter, text: str) -> list[str]:
    doc = Document(text=text, cursor_position=len(text))
    return [c.text for c in completer.get_completions(doc, None)]


class TestSlashCommandCompleter:
    def test_sin_barra_no_devuelve_nada(self) -> None:
        completer = SlashCommandCompleter(COMMANDS)
        assert _completions(completer, "help") == []

    def test_todas_las_comandos_con_barra_vacia(self) -> None:
        completer = SlashCommandCompleter(COMMANDS)
        resultados = _completions(completer, "/")
        assert len(resultados) == len(COMMANDS)
        assert "/help" in resultados

    def test_filtra_por_nombre(self) -> None:
        completer = SlashCommandCompleter(COMMANDS)
        resultados = _completions(completer, "/hel")
        assert "/help" in resultados
        assert "/exit" not in resultados

    def test_filtra_por_descripcion(self) -> None:
        completer = SlashCommandCompleter(COMMANDS)
        resultados = _completions(completer, "/salir")
        assert "/exit" in resultados

    def test_comando_proyecto_disponible_con_proyecto(self) -> None:
        session = FakeSession(project="demo")
        completer = SlashCommandCompleter(COMMANDS, session=session)
        resultados = _completions(completer, "/compilar")
        assert "/compilar" in resultados

    def test_comando_proyecto_bloqueado_sin_proyecto(self) -> None:
        session = FakeSession(project=None)
        completer = SlashCommandCompleter(COMMANDS, session=session)
        resultados = _completions(completer, "/compilar")
        assert "/compilar" in resultados
        # El texto display_meta contiene candado, pero el completion sigue apareciendo.

    def test_comando_capitulo_disponible(self) -> None:
        node = SimpleNamespace(proyecto="demo", arco="001_arc", capitulo="001_cap")
        session = FakeSession(project="demo", node=node)
        completer = SlashCommandCompleter(COMMANDS, session=session)
        resultados = _completions(completer, "/redactar")
        assert "/redactar" in resultados

    def test_comando_capitulo_bloqueado(self) -> None:
        session = FakeSession(project="demo", node=None)
        completer = SlashCommandCompleter(COMMANDS, session=session)
        resultados = _completions(completer, "/redactar")
        assert "/redactar" in resultados


    def test_autocompletado_argumentos_exportar(self) -> None:
        completer = SlashCommandCompleter(COMMANDS)
        resultados = _completions(completer, "/exportar ")
        assert "capitulo" in resultados
        assert "arco" in resultados
        assert "obra" in resultados

    def test_autocompletado_argumentos_exportar_formato(self) -> None:
        completer = SlashCommandCompleter(COMMANDS)
        resultados = _completions(completer, "/exportar arco ")
        assert "epub" in resultados
        assert "md" in resultados

    def test_autocompletado_argumentos_filtra_por_prefijo(self) -> None:
        completer = SlashCommandCompleter(COMMANDS)
        resultados = _completions(completer, "/tema o")
        assert "oscuro" in resultados
        assert "claro" not in resultados

    def test_no_completa_comandos_cuando_escribe_argumentos(self) -> None:
        completer = SlashCommandCompleter(COMMANDS)
        resultados = _completions(completer, "/exportar cap")
        assert "/exportar" not in resultados
        assert "capitulo" in resultados
