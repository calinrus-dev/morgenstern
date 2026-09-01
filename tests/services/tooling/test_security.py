"""Tests para el módulo de seguridad de tooling."""

from __future__ import annotations

from pathlib import Path

import pytest

from herramientas.services.tooling.errors import ToolSecurityError
from herramientas.services.tooling.security import (
    MAX_READ_BYTES,
    MAX_STAGING_BYTES,
    PROHIBITED_SUFFIXES,
    resolver_ruta_lectura,
    validar_ruta_staging,
    validar_tamano_staging,
)


@pytest.fixture
def proyecto(tmp_path: Path) -> Path:
    return tmp_path / "proyectos" / "test"


def test_resolver_ruta_relativa(proyecto: Path) -> None:
    proyecto.mkdir(parents=True)
    ruta = resolver_ruta_lectura("notas.md", proyecto)
    assert ruta == proyecto / "notas.md"


def test_resolver_ruta_vacia(proyecto: Path) -> None:
    with pytest.raises(ToolSecurityError, match="vacía"):
        resolver_ruta_lectura("", proyecto)


def test_resolver_path_traversal(proyecto: Path) -> None:
    proyecto.mkdir(parents=True)
    with pytest.raises(ToolSecurityError, match="fuera del proyecto"):
        resolver_ruta_lectura("../fuera.md", proyecto)


def test_resolver_extension_prohibida(proyecto: Path) -> None:
    proyecto.mkdir(parents=True)
    for sufijo in PROHIBITED_SUFFIXES:
        with pytest.raises(ToolSecurityError, match="prohibido"):
            resolver_ruta_lectura(f"config{sufijo}", proyecto)


def test_validar_ruta_staging_ok(proyecto: Path) -> None:
    staging = proyecto / ".agentes" / "staging"
    ruta = staging / "abc" / "texto.md"
    validar_ruta_staging(ruta, staging)


def test_validar_ruta_staging_falla_fuera(proyecto: Path) -> None:
    staging = proyecto / ".agentes" / "staging"
    with pytest.raises(ToolSecurityError, match="no está dentro"):
        validar_ruta_staging(proyecto / "texto.md", staging)


def test_validar_tamano_staging() -> None:
    validar_tamano_staging("x" * 100)
    from herramientas.services.tooling.errors import ToolRegistryError

    with pytest.raises(ToolRegistryError, match="tamaño"):
        validar_tamano_staging("x" * (MAX_STAGING_BYTES + 1))


def test_constantes_exportadas() -> None:
    assert MAX_READ_BYTES == 100_000
    assert MAX_STAGING_BYTES == 500_000
    assert ".env" in PROHIBITED_SUFFIXES
