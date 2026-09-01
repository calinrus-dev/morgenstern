"""Tests del parseo de input del CLI conversacional."""

from __future__ import annotations

import pytest

from herramientas.conversational_cli.input_handler import parse_input


@pytest.mark.parametrize(
    ("text", "is_command", "command", "args", "attachments"),
    [
        ("/help", True, "/help", "", []),
        ("/project demo", True, "/project", "demo", []),
        ("hola @adjunto.txt", False, "", "hola", ["adjunto.txt"]),
        ("/export epub @proyectos/x/cap.md", True, "/export", "epub", ["proyectos/x/cap.md"]),
    ],
)
def test_parse_input(
    text: str,
    is_command: bool,
    command: str,
    args: str,
    attachments: list[str],
) -> None:
    result = parse_input(text)
    assert result == (is_command, command, args, attachments)


@pytest.mark.parametrize(
    ("alias", "canonical"),
    [
        ("/projects", "/project"),
        ("/nodes", "/node"),
        ("/chats", "/chat"),
        ("/models", "/model"),
    ],
)
def test_parse_input_resolves_aliases(alias: str, canonical: str) -> None:
    result = parse_input(alias)
    assert result == (True, canonical, "", [])
