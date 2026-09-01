"""Tests de validación de --tipo-obra en `morgen init` (cli headless)."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from herramientas import cli as cli_mod


@pytest.fixture
def tmp_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Redirige todo el ROOT_DIR a un path temporal."""
    monkeypatch.setattr(cli_mod.config, "ROOT_DIR", tmp_path)
    monkeypatch.setattr("herramientas.bricks.ROOT_DIR", tmp_path)
    monkeypatch.setattr(cli_mod.paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(cli_mod.paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
    return tmp_path


def _args(slug: str, tipo_obra: str, esquema: str | None = None) -> SimpleNamespace:
    return SimpleNamespace(
        slug=slug,
        nombre="Demo",
        tipo_obra=tipo_obra,
        esquema=esquema,
        genero=None,
        subgenero=None,
        tono=None,
        estilo=None,
        pov=None,
        voz=None,
        narrador=None,
        publico=None,
        longitud=None,
        objetivo=None,
    )


@pytest.mark.asyncio
async def test_tipo_obra_invalido_falla_listando_validos(tmp_root: Path) -> None:
    with pytest.raises(SystemExit, match="no válido"):
        await cli_mod.cmd_init(_args("demo_bad", "cuento"))


@pytest.mark.asyncio
async def test_tipo_obra_invalido_no_crea_proyecto(tmp_root: Path) -> None:
    with pytest.raises(SystemExit):
        await cli_mod.cmd_init(_args("demo_bad2", "guion"))
    assert not (tmp_root / "proyectos" / "demo_bad2").exists()


@pytest.mark.asyncio
async def test_tipo_obra_valido_ok(tmp_root: Path) -> None:
    codigo = await cli_mod.cmd_init(_args("demo_ok", "manual_tecnico"))
    assert codigo == 0
    assert (tmp_root / "proyectos" / "demo_ok" / "config_proyecto.md").exists()


@pytest.mark.asyncio
async def test_esquema_explicito_valido_ok(tmp_root: Path) -> None:
    codigo = await cli_mod.cmd_init(_args("demo_ens", "ensayo"))
    assert codigo == 0


def test_parse_args_rechaza_tipo_obra_invalido() -> None:
    with pytest.raises(SystemExit):
        cli_mod.parse_args(
            ["init", "--slug", "x", "--nombre", "X", "--tipo-obra", "guion"]
        )
