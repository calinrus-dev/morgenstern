"""Tests de previews de estructura resueltos vía WorkSchema (no rutas hardcodeadas)."""

from __future__ import annotations

from pathlib import Path

import pytest

from herramientas import bricks
from herramientas import paths as paths_mod
from herramientas.services import StructureService


@pytest.fixture
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
    monkeypatch.setattr(bricks, "ROOT_DIR", tmp_path)
    return tmp_path


def _crear_proyecto(root: Path, slug: str, tipo_obra: str) -> Path:
    base = root / "proyectos" / slug
    base.mkdir(parents=True)
    (base / "config_proyecto.md").write_text(
        f"- **Tipo de obra:** {tipo_obra}\n", encoding="utf-8"
    )
    return base


def test_preview_arc_novela_muestra_arcos(root: Path) -> None:
    _crear_proyecto(root, "nov", "novela")
    preview = StructureService().preview_create_arc("nov", slug="genesis", titulo="Génesis")
    assert "proyectos/nov/arcos/001_genesis/" in preview
    assert "Arco" in preview
    assert "capitulos/ (vacío)" in preview


def test_preview_arc_manual_muestra_partes(root: Path) -> None:
    _crear_proyecto(root, "man", "manual_tecnico")
    preview = StructureService().preview_create_arc("man", slug="intro", titulo="Introducción")
    assert "proyectos/man/partes/001_intro/" in preview
    assert "Parte" in preview
    assert "arcos" not in preview


def test_preview_chapter_manual_muestra_partes_y_secciones(root: Path) -> None:
    base = _crear_proyecto(root, "man2", "manual_tecnico")
    (base / "partes" / "001_intro" / "capitulos").mkdir(parents=True)
    preview = StructureService().preview_create_chapter(
        "man2", arco="001_intro", slug="instalacion", titulo="Instalación"
    )
    assert "proyectos/man2/partes/001_intro/capitulos/001_instalacion/" in preview
    assert "secciones/ (vacío)" in preview
    assert "arcos" not in preview


def test_preview_chapter_novela_sigue_arcos_y_capitulos(root: Path) -> None:
    base = _crear_proyecto(root, "nov2", "novela")
    (base / "arcos" / "001_acto" / "capitulos").mkdir(parents=True)
    preview = StructureService().preview_create_chapter(
        "nov2", arco="001_acto", slug="despertar", titulo="Despertar"
    )
    assert "proyectos/nov2/arcos/001_acto/capitulos/001_despertar/" in preview
    assert "metrica_tension.json" in preview


def test_preview_chapter_manual_sin_metrica_tension(root: Path) -> None:
    base = _crear_proyecto(root, "man3", "manual_tecnico")
    (base / "partes" / "001_intro" / "capitulos").mkdir(parents=True)
    preview = StructureService().preview_create_chapter(
        "man3", arco="001_intro", slug="cap", titulo="Cap"
    )
    assert "metrica_tension.json" not in preview
