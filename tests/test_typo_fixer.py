"""Tests del normalizador tipográfico."""

from __future__ import annotations

import pytest

from herramientas.typo_fixer import normalizar_texto


@pytest.mark.parametrize(
    ("entrada", "esperado"),
    [
        ('"Hola mundo"', "«Hola mundo»"),
        ('"Hola" y "adiós"', "«Hola» y «adiós»"),
        ("Hola , mundo .", "Hola, mundo."),
        ("Hola... mundo", "Hola… mundo"),
        ("Hola -- mundo", "Hola — mundo"),
        ("Texto — inciso", "Texto — inciso"),
        ("Hola   mundo", "Hola mundo"),
        ("— Diálogo", "—Diálogo"),
    ],
)
def test_normalizar_texto(entrada: str, esperado: str) -> None:
    assert normalizar_texto(entrada) == esperado


def test_preserva_saltos_de_linea() -> None:
    entrada = "Línea 1\n\nLínea 2"
    assert normalizar_texto(entrada) == entrada


def test_protege_frontmatter_fence_y_url() -> None:
    """Solo la prosa se normaliza; frontmatter, fences y URLs quedan intactos."""
    entrada = (
        "---\n"
        'titulo: "Mi novela"\n'
        "slug: mi-novela--test\n"
        "---\n"
        'Capítulo "inicial"...\n'
        "\n"
        "```python\n"
        'x = a -- b  # comentario con "comillas" y --operador\n'
        "```\n"
        "\n"
        "Visita https://ejemplo.com/pagina--con--guiones para más...\n"
    )
    esperado = (
        "---\n"
        'titulo: "Mi novela"\n'
        "slug: mi-novela--test\n"
        "---\n"
        "Capítulo «inicial»…\n"
        "\n"
        "```python\n"
        'x = a -- b  # comentario con "comillas" y --operador\n'
        "```\n"
        "\n"
        "Visita https://ejemplo.com/pagina--con--guiones para más…\n"
    )
    assert normalizar_texto(entrada) == esperado


@pytest.mark.parametrize("separador", ["---", "***", "___"])
def test_preserva_separadores_markdown(separador: str) -> None:
    entrada = f"Sección uno.\n\n{separador}\n\nSección dos."
    assert normalizar_texto(entrada) == entrada


def test_preserva_codigo_inline() -> None:
    entrada = 'Usa `git commit --amend` y luego "listo"...'
    assert normalizar_texto(entrada) == "Usa `git commit --amend` y luego «listo»…"


def test_dialogo_en_prosa_se_normaliza() -> None:
    entrada = '— "Buenas" —dijo él— ¿qué tal...'
    assert normalizar_texto(entrada) == "—«Buenas» —dijo él— ¿qué tal…"
