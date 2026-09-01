"""Tests de la unificación del filtrado de personajes (services.character_filter)."""

from __future__ import annotations

from pathlib import Path

import pytest

from herramientas import orquestador as orq_mod
from herramientas import paths as paths_mod
from herramientas.orquestador import MotorMorgenstern
from herramientas.services import ContextBuilder
from herramientas.services.character_filter import (
    filtrar_personajes,
    obtener_aliases,
)


@pytest.fixture
def proyecto(tmp_path: Path) -> Path:
    base = tmp_path / "proyectos" / "demo"
    base.mkdir(parents=True)
    (base / "config_proyecto.md").write_text("# cfg", encoding="utf-8")
    return base


def _crear_personaje(base: Path, carpeta: str, ficha: str = "ficha") -> Path:
    pj = base / "personajes" / carpeta
    pj.mkdir(parents=True)
    (pj / "ficha.md").write_text(ficha, encoding="utf-8")
    (pj / "evolucion.md").write_text("evo", encoding="utf-8")
    (pj / "relaciones.md").write_text("rel", encoding="utf-8")
    return pj


def test_ana_no_matchea_ventana(proyecto: Path) -> None:
    """Coincidencia de palabra completa: 'ana' no debe matchear 'ventana'."""
    _crear_personaje(proyecto, "001_ana")
    assert filtrar_personajes(proyecto, "Se asomó a la ventana del tren.") == []


def test_nombre_dos_letras_no_matchea_solo(proyecto: Path) -> None:
    """Candidatos de menos de 3 caracteres se ignoran ('al' ≠ preposición 'al')."""
    _crear_personaje(proyecto, "001_al")
    assert filtrar_personajes(proyecto, "Fui al mercado.") == []


def test_nombre_propio_si_matchea_como_palabra(proyecto: Path) -> None:
    _crear_personaje(proyecto, "001_ana")
    rutas = filtrar_personajes(proyecto, "Ana cruzó la plaza a pie.")
    assert len(rutas) == 3


def test_alias_yaml_funciona(proyecto: Path) -> None:
    _crear_personaje(proyecto, "001_chloe", ficha="---\naliases: [chlo]\n---\n# Chloe")
    rutas = filtrar_personajes(proyecto, "Aparece chlo en la taberna.")
    assert {r.name for r in rutas} == {"ficha.md", "evolucion.md", "relaciones.md"}


def test_alias_markdown_funciona(proyecto: Path) -> None:
    _crear_personaje(proyecto, "003_asha", ficha="# Asha\n- **Alias:** ceniza")
    rutas = filtrar_personajes(proyecto, "El fuego y la ceniza cayeron.")
    assert len(rutas) == 3


def test_sin_modulares_solo_devuelve_ficha(proyecto: Path) -> None:
    _crear_personaje(proyecto, "001_vlad")
    rutas = filtrar_personajes(proyecto, "Vlad caminaba.", incluir_fichas_modulares=False)
    assert [r.name for r in rutas] == ["ficha.md"]


def test_obtener_aliases_string_csv(tmp_path: Path) -> None:
    ficha = tmp_path / "ficha.md"
    ficha.write_text('---\nalias: "vlad, tenebris"\n---\n# X', encoding="utf-8")
    assert obtener_aliases(ficha) == ["vlad", "tenebris"]


def test_orquestador_y_context_builder_comparten_semantica(
    proyecto: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Ambos consumidores delegan en la misma implementación y coinciden."""
    _crear_personaje(proyecto, "001_ana")
    monkeypatch.setattr(paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
    monkeypatch.setattr(orq_mod, "ROOT_DIR", tmp_path)

    motor = MotorMorgenstern(num_workers=1, proveedor_llm="mock")
    builder = ContextBuilder("demo")

    texto = "Se asomó a la ventana; al rato llegó Ana."
    rutas_motor = motor._filtrar_personajes("demo", texto)
    rutas_builder = builder._filtrar_personajes(texto)
    assert rutas_motor == rutas_builder
    assert len(rutas_motor) == 3

    # Falso positivo clásico: solo aparece 'ventana'.
    assert motor._filtrar_personajes("demo", "Solo la ventana.") == []
    assert builder._filtrar_personajes("Solo la ventana.") == []
