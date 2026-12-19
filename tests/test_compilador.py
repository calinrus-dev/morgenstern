"""Tests para CompiladorEPUB."""

from __future__ import annotations

from xml.etree import ElementTree
from zipfile import ZipFile

import pytest

from herramientas import bricks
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


def test_epub_de_saga_conserva_tomos_y_arcos_homonimos(tmp_path):
    bricks.init_proyecto("saga", esquema="saga")
    titulos = []
    for numero_tomo, tomo in enumerate(("Tomo Uno", "Tomo Dos"), start=1):
        nivel_tomo = bricks.crear_nivel("saga", titulo=tomo)
        for numero_arco, arco in enumerate(("Apertura", "Cierre"), start=1):
            nivel_arco = bricks.crear_nivel("saga", nivel_tomo.name, titulo=arco)
            capitulo = bricks.crear_nivel("saga", nivel_tomo.name, nivel_arco.name, titulo="Carta")
            titulo = f"Tomo {numero_tomo}, arco {numero_arco}"
            titulos.append(titulo)
            (capitulo / "texto_v001.md").write_text(f"# {titulo}", encoding="utf-8")

    salida = CompiladorEPUB("saga", "Saga", "Autora").compilar(tmp_path / "saga.epub")
    xhtml = {"x": "http://www.w3.org/1999/xhtml"}
    opf = {"p": "http://www.idpf.org/2007/opf"}
    with ZipFile(salida) as archivo:
        paquete = ElementTree.fromstring(archivo.read("EPUB/content.opf"))
        spine = paquete.findall("p:spine/p:itemref", opf)
        assert [item.get("idref") for item in spine] == ["nav", "cap1", "cap2", "cap3", "cap4"]
        for numero, titulo in enumerate(titulos, start=1):
            assert titulo in archivo.read(f"EPUB/capitulo_{numero}.xhtml").decode()
        indice = ElementTree.fromstring(archivo.read("EPUB/nav.xhtml"))

    tomos = indice.findall("x:body/x:nav/x:ol/x:li", xhtml)
    assert [tomo.findtext("x:a", namespaces=xhtml) for tomo in tomos] == ["Tomo Uno", "Tomo Dos"]
    for tomo in tomos:
        arcos = tomo.findall("x:ol/x:li", xhtml)
        assert [arco.findtext("x:a", namespaces=xhtml) for arco in arcos] == ["Apertura", "Cierre"]
    hojas = indice.findall("x:body/x:nav/x:ol/x:li/x:ol/x:li/x:ol/x:li/x:a", xhtml)
    assert [hoja.text for hoja in hojas] == titulos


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


def test_compilar_migra_cache_antigua(tmp_path, monkeypatch):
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
    assert mm.cargar().hash_archivo_epub == mm.hash_archivo(output)
    with monkeypatch.context() as contexto:
        contexto.setattr(comp, "_escribir_epub", lambda _: pytest.fail("Se regeneró el EPUB"))
        assert comp.compilar(output, manifest_manager=mm) == output


def test_css_default_no_vacio():
    assert "body" in CSS_DEFAULT


@pytest.mark.parametrize("escritura_interrumpida", [True, False])
def test_recompilacion_fallida_conserva_edicion_anterior(tmp_path, escritura_interrumpida):
    from unittest.mock import patch

    from herramientas.services import ManifestManager

    mm = ManifestManager("test")
    comp = CompiladorEPUB("test", "T", "A")
    cap_dir = comp.ruta_proyecto / "arcos" / "001_arco" / "capitulos" / "001_cap"
    cap_dir.mkdir(parents=True)
    fuente = cap_dir / "texto_v1.md"
    fuente.write_text("# Primera edición", encoding="utf-8")
    destino = tmp_path / "salida" / "libro.epub"
    comp.compilar(destino, manifest_manager=mm)
    previa = destino.read_bytes()
    manifest_previo = mm.ruta.read_bytes()
    fuente.write_text("# Segunda edición", encoding="utf-8")

    def escribir_parcial(temporal):
        temporal.write_bytes(b"EPUB incompleto")
        if escritura_interrumpida:
            raise OSError("Disco lleno")

    with (
        patch.object(comp, "_escribir_epub", escribir_parcial),
        pytest.raises(OSError if escritura_interrumpida else ValueError),
    ):
        comp.compilar(destino, manifest_manager=mm)
    assert destino.read_bytes() == previa
    assert mm.ruta.read_bytes() == manifest_previo
    assert list(destino.parent.iterdir()) == [destino]
