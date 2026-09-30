"""Tests del parseo de input del CLI conversacional."""

from __future__ import annotations

import pytest

from herramientas.conversational_cli.input_handler import parse_input, split_command_args


@pytest.mark.parametrize(
    ("text", "is_command", "command", "args", "attachments"),
    [
        ("/help", True, "/help", "", []),
        ("/project demo", True, "/project", "demo", []),
        ("hola @adjunto.txt", False, "", "hola", ["adjunto.txt"]),
        ("/export epub @proyectos/x/cap.md", True, "/export", "epub", ["proyectos/x/cap.md"]),
        (
            '/export epub @"C:\\Mis Obras\\capitulo.md"',
            True,
            "/export",
            "epub",
            ["C:\\Mis Obras\\capitulo.md"],
        ),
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


@pytest.mark.parametrize(
    ("args", "expected"),
    [
        ('project "Mi obra"', ["project", "Mi obra"]),
        ('export epub "C:\\Mis Obras\\libro.md"', ["export", "epub", "C:\\Mis Obras\\libro.md"]),
        ("create character 'Ada Lovelace' --rol protagonista", [
            "create", "character", "Ada Lovelace", "--rol", "protagonista"
        ]),
    ],
)
def test_split_command_args_respeta_comillas_y_backslashes(
    args: str, expected: list[str]
) -> None:
    assert split_command_args(args) == expected


def test_split_command_args_rechaza_comillas_sin_cerrar() -> None:
    with pytest.raises(ValueError, match="Argumentos inválidos"):
        split_command_args('project "Mi obra')


def test_email_is_not_an_attachment() -> None:
    assert parse_input("Contacta con autor@example.com") == (
        False, "", "Contacta con autor@example.com", []
    )


def test_create_preserves_at_signs_in_titles() -> None:
    args = 'project example --nombre "Cartas @medianoche"'
    assert parse_input("/CREATE " + args) == (True, "/create", args, [])
