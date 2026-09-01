"""Tests para los conversores de esquemas OpenAI/Anthropic."""

from __future__ import annotations

from herramientas.services.tooling.formatters import (
    obtener_esquema_herramientas_anthropic,
    obtener_esquema_herramientas_openai,
)
from herramientas.services.tooling.schema import schema_interno


def test_openai_incluye_todas_las_herramientas() -> None:
    interno = schema_interno()
    openai = obtener_esquema_herramientas_openai()
    assert len(openai) == len(interno)
    nombres = {item["function"]["name"] for item in openai}
    assert nombres == {h["nombre"] for h in interno}


def test_openai_read_tiene_parametros_correctos() -> None:
    openai = obtener_esquema_herramientas_openai()
    read = next(item for item in openai if item["function"]["name"] == "read")
    props = read["function"]["parameters"]["properties"]
    assert "ruta" in props
    assert props["ruta"]["type"] == "string"
    assert "ruta" in read["function"]["parameters"]["required"]


def test_anthropic_incluye_todas_las_herramientas() -> None:
    interno = schema_interno()
    anthropic = obtener_esquema_herramientas_anthropic()
    assert len(anthropic) == len(interno)
    nombres = {item["name"] for item in anthropic}
    assert nombres == {h["nombre"] for h in interno}


def test_anthropic_status_sin_required() -> None:
    anthropic = obtener_esquema_herramientas_anthropic()
    status = next(item for item in anthropic if item["name"] == "status")
    assert "required" not in status["input_schema"]


def test_anthropic_create_chapter_tiene_required() -> None:
    anthropic = obtener_esquema_herramientas_anthropic()
    chapter = next(item for item in anthropic if item["name"] == "create_chapter")
    assert set(chapter["input_schema"]["required"]) == {"arco", "slug", "titulo"}
