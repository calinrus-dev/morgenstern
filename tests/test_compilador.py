"""Tests para CompiladorEPUB."""

from __future__ import annotations

import pytest

from herramientas import compilador as comp_mod
from herramientas.compilador import CSS_DEFAULT, CompiladorEPUB


def test_coincide_exacto():
    assert CompiladorEPUB._coincide("001_genesis", "001_genesis")


def test_coincide_por_slug():
    assert CompiladorEPUB._coincide("001_genesis", "genesis")
    assert not CompiladorEPUB._coincide("001_genesis", "otro")


def test_compilador_lista_capitulos_ultima_version(tmp_path, monkeypatch):
    monkeypatch.setattr(comp_mod, "ROOT_DIR", tmp_path)
    proyecto = tmp_path / "proyectos" / "test"
    cap_dir = proyecto / "arcos" / "001_arco" / "capitulos" / "001_cap"
    cap_dir.mkdir(parents=True)
    (cap_dir / "texto_v1.md").write_text("# Cap", encoding="utf-8")
    (cap_dir / "texto_v2.md").write_text("# Cap 2", encoding="utf-8")
    comp = CompiladorEPUB("test", "T", "A")
    capitulos = comp._listar_capitulos()
    assert len(capitulos) == 1
    assert capitulos[0].name == "texto_v2.md"


def test_listar_capitulos_filtra_arco_capitulo(tmp_path, monkeypatch):
    monkeypatch.setattr(comp_mod, "ROOT_DIR", tmp_path)
    proyecto = tmp_path / "proyectos" / "test"
    for arco, cap in [("001_a", "001_c1"), ("002_b", "002_c2")]:
        cap_dir = proyecto / "arcos" / arco / "capitulos" / cap
        cap_dir.mkdir(parents=True)
        (cap_dir / "texto_v1.md").write_text("# Cap", encoding="utf-8")
    comp = CompiladorEPUB("test", "T", "A", arco="a", capitulo="c1")
    capitulos = comp._listar_capitulos()
    assert len(capitulos) == 1


def test_hash_capitulos(tmp_path, monkeypatch):
    monkeypatch.setattr(comp_mod, "ROOT_DIR", tmp_path)
    proyecto = tmp_path / "proyectos" / "test"
    cap_dir = proyecto / "arcos" / "001_arco" / "capitulos" / "001_cap"
    cap_dir.mkdir(parents=True)
    (cap_dir / "texto_v1.md").write_text("# Cap", encoding="utf-8")
    comp = CompiladorEPUB("test", "T", "A")
    h1 = comp.hash_capitulos()
    h2 = comp.hash_capitulos()
    assert h1 == h2


def test_markdown_a_html():
    comp = CompiladorEPUB("test", "T", "A")
    html = comp._markdown_a_html("# Título\n\nPárrafo.")
    assert "Título" in html
    assert "Párrafo." in html
    assert "style.css" in html


def test_compilar_sin_capitulos(tmp_path, monkeypatch):
    monkeypatch.setattr(comp_mod, "ROOT_DIR", tmp_path)
    proyecto = tmp_path / "proyectos" / "test"
    (proyecto / "arcos").mkdir(parents=True)
    comp = CompiladorEPUB("test", "T", "A")
    with pytest.raises(ValueError, match="No hay capítulos"):
        comp.compilar(tmp_path / "out.epub")


def test_compilar_usa_cache(tmp_path, monkeypatch):
    from herramientas.services import ManifestManager

    monkeypatch.setattr(comp_mod, "ROOT_DIR", tmp_path)
    proyecto = tmp_path / "proyectos" / "test"
    cap_dir = proyecto / "arcos" / "001_arco" / "capitulos" / "001_cap"
    cap_dir.mkdir(parents=True)
    (cap_dir / "texto_v1.md").write_text("# Cap", encoding="utf-8")

    mm = ManifestManager("test")
    manifest = mm.cargar()
    manifest.hash_epub = CompiladorEPUB("test", "T", "A").hash_capitulos()
    mm.guardar(manifest)

    output = proyecto / "distribucion" / "test.epub"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("epub", encoding="utf-8")

    comp = CompiladorEPUB("test", "T", "A")
    ruta = comp.compilar(output, manifest_manager=mm)
    assert ruta == output


def test_css_default_no_vacio():
    assert "body" in CSS_DEFAULT
