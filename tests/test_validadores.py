"""Tests para validadores."""

from __future__ import annotations

import zipfile
from typing import Any

from herramientas import config
from herramientas import validadores as val_mod
from herramientas.validadores import ValidadorMorgenstern, contar_tokens_reales


def test_contar_tokens_reales_estima_sin_tiktoken(monkeypatch):
    monkeypatch.setitem(__import__("sys").modules, "tiktoken", None)
    assert contar_tokens_reales("abc") == int(3 * 0.30)


def test_validar_estructura_ip_exito(tmp_path):
    proyecto = tmp_path / "proyecto"
    for carpeta in (
        "mundo/setting",
        "mundo/sistemas",
        "mundo/geografia/mapa",
        "personajes",
        "tension",
        "linea_temporal",
        "arcos",
    ):
        (proyecto / carpeta).mkdir(parents=True)
    for archivo in (
        "config_proyecto.md",
        "mundo/setting/genero.md",
        "mundo/setting/tono.md",
        "mundo/setting/reglas_del_mundo.md",
        "mundo/eventos_pasivos.md",
        "mundo/geografia/facciones.md",
        "tension/curva_maestra.md",
        "linea_temporal/cronologia.md",
    ):
        (proyecto / archivo).write_text("# x", encoding="utf-8")
    assert ValidadorMorgenstern.validar_estructura_ip(proyecto)


def test_validar_estructura_ip_falla_si_falta_carpeta(tmp_path):
    proyecto = tmp_path / "proyecto"
    proyecto.mkdir()
    assert not ValidadorMorgenstern.validar_estructura_ip(proyecto)


def test_validar_formato_tipografico_exito(tmp_path):
    ruta = tmp_path / "cap.md"
    ruta.write_text("# Capítulo 1\n\n—Hola, dijo Vlad.", encoding="utf-8")
    assert ValidadorMorgenstern.validar_formato_tipografico(ruta)


def test_validar_formato_tipografico_detecta_guion_corto(tmp_path):
    ruta = tmp_path / "cap.md"
    ruta.write_text("# Capítulo 1\n\n-Hola.", encoding="utf-8")
    assert not ValidadorMorgenstern.validar_formato_tipografico(ruta)


def test_validar_formato_tipografico_detecta_filler(tmp_path):
    ruta = tmp_path / "cap.md"
    ruta.write_text("# Capítulo 1\n\nEn conclusión, todo fue genial.", encoding="utf-8")
    assert not ValidadorMorgenstern.validar_formato_tipografico(ruta)


def test_validar_formato_tipografico_falta_h1(tmp_path):
    ruta = tmp_path / "cap.md"
    ruta.write_text("Texto sin título.", encoding="utf-8")
    assert not ValidadorMorgenstern.validar_formato_tipografico(ruta)


def test_preestimar_costes(tmp_path):
    ruta = tmp_path / "contexto.md"
    ruta.write_text("x " * 1000, encoding="utf-8")
    assert ValidadorMorgenstern.preestimar_costes(ruta, limite_tokens=1_000_000)


def test_preestimar_costes_rechaza_limite(tmp_path):
    ruta = tmp_path / "contexto.md"
    ruta.write_text("x " * 1000, encoding="utf-8")
    assert not ValidadorMorgenstern.preestimar_costes(ruta, limite_tokens=1)


def _container_xml() -> str:
    return (
        '<container><rootfiles>'
        '<rootfile media-type="application/oebps-package+xml" '
        'full-path="content.opf"/></rootfiles></container>'
    )


def test_validar_epub_exito(tmp_path, monkeypatch):
    epub = tmp_path / "test.epub"
    with zipfile.ZipFile(epub, "w") as zf:
        zf.writestr("mimetype", "application/epub+zip")
        zf.writestr("META-INF/container.xml", _container_xml())
        zf.writestr("content.opf", "<package/>")

    import sys
    import types

    class FakeBook:
        def get_items(self):
            return [object()]

    fake_ebooklib = types.ModuleType("ebooklib")
    fake_epub = types.ModuleType("ebooklib.epub")
    fake_epub.read_epub = staticmethod(lambda _ruta: FakeBook())
    fake_ebooklib.epub = fake_epub
    monkeypatch.setitem(sys.modules, "ebooklib", fake_ebooklib)
    monkeypatch.setitem(sys.modules, "ebooklib.epub", fake_epub)
    assert ValidadorMorgenstern.validar_epub(epub)


def test_validar_epub_rechaza_sin_mimetype(tmp_path):
    epub = tmp_path / "test.epub"
    with zipfile.ZipFile(epub, "w") as zf:
        zf.writestr("otro.txt", "x")
    assert not ValidadorMorgenstern.validar_epub(epub)


def test_validar_ficha_personaje_exito(tmp_path):
    ficha = tmp_path / "ficha.md"
    secciones = "\n\n".join([
        "## IDENTIDAD",
        "## APARIENCIA FISICA",
        "## PSIQUE Y PERSONALIDAD",
        "## INTERACCIONES",
    ])
    ficha.write_text(secciones, encoding="utf-8")
    assert ValidadorMorgenstern.validar_ficha_personaje(ficha)


def test_validar_ficha_personaje_falla(tmp_path):
    ficha = tmp_path / "ficha.md"
    ficha.write_text("## IDENTIDAD", encoding="utf-8")
    assert not ValidadorMorgenstern.validar_ficha_personaje(ficha)


def test_parse_args():
    args = val_mod._parse_args(["--proyecto", "p", "--arco", "a", "--capitulo", "c"])
    assert args.proyecto == "p"
    assert args.arco == "a"
    assert args.capitulo == "c"


def test_main_archivo(tmp_path):
    ruta = tmp_path / "cap.md"
    ruta.write_text("# Cap\n\n—Hola.", encoding="utf-8")
    val_mod.main(["--archivo", str(ruta)])


def test_main_ficha(tmp_path):
    ficha = tmp_path / "ficha.md"
    secciones = "\n\n".join([
        "## IDENTIDAD",
        "## APARIENCIA FISICA",
        "## PSIQUE Y PERSONALIDAD",
        "## INTERACCIONES",
    ])
    ficha.write_text(secciones, encoding="utf-8")
    val_mod.main(["--ficha", str(ficha)])


def test_main_contexto(tmp_path):
    ctx = tmp_path / "contexto.md"
    ctx.write_text("x " * 10, encoding="utf-8")
    val_mod.main(["--contexto", str(ctx), "--limite-tokens", "100000"])


def test_main_epub(tmp_path, monkeypatch):
    epub = tmp_path / "test.epub"
    with zipfile.ZipFile(epub, "w") as zf:
        zf.writestr("mimetype", "application/epub+zip")
        zf.writestr("META-INF/container.xml", _container_xml())
        zf.writestr("content.opf", "<package/>")

    import sys
    import types

    class FakeBook:
        def get_items(self):
            return [object()]

    fake_ebooklib = types.ModuleType("ebooklib")
    fake_epub = types.ModuleType("ebooklib.epub")
    fake_epub.read_epub = staticmethod(lambda _ruta: FakeBook())
    fake_ebooklib.epub = fake_epub
    monkeypatch.setitem(sys.modules, "ebooklib", fake_ebooklib)
    monkeypatch.setitem(sys.modules, "ebooklib.epub", fake_epub)
    val_mod.main(["--epub", str(epub)])


def test_validar_formato_multiples_h1(tmp_path):
    ruta = tmp_path / "cap.md"
    ruta.write_text("# A\n\n# B\n\n—Hola.", encoding="utf-8")
    assert not ValidadorMorgenstern.validar_formato_tipografico(ruta)


def test_validar_formato_espacios_final_linea(tmp_path):
    ruta = tmp_path / "cap.md"
    ruta.write_text("# Cap\n\n—Hola.  ", encoding="utf-8")
    assert not ValidadorMorgenstern.validar_formato_tipografico(ruta)


def test_validar_epub_badzip(tmp_path):
    epub = tmp_path / "fake.epub"
    epub.write_text("no es zip", encoding="utf-8")
    assert not ValidadorMorgenstern.validar_epub(epub)


def test_contar_tokens_reales_con_tiktoken(monkeypatch):
    import sys
    import types

    fake_encoding = types.SimpleNamespace(encode=lambda texto: list(texto))
    fake_tiktoken = types.ModuleType("tiktoken")
    fake_tiktoken.encoding_for_model = lambda _m: fake_encoding
    fake_tiktoken.get_encoding = lambda _e: fake_encoding
    monkeypatch.setitem(sys.modules, "tiktoken", fake_tiktoken)
    assert contar_tokens_reales("abcd") == 4


CARPETAS_ESTRUCTURA = (
    "mundo/sistemas",
    "mundo/geografia/mapa",
    "personajes",
    "tension",
    "linea_temporal",
    "arcos",
)
ARCHIVOS_ESTRUCTURA = (
    "mundo/eventos_pasivos.md",
    "mundo/geografia/facciones.md",
    "tension/curva_maestra.md",
    "linea_temporal/cronologia.md",
)


def _crear_estructura_minima(proyecto: Any) -> Any:
    (proyecto / "config_proyecto.md").write_text("# x", encoding="utf-8")
    (proyecto / "mundo/setting").mkdir(parents=True)
    for nombre in ("genero.md", "tono.md", "reglas_del_mundo.md"):
        (proyecto / "mundo/setting" / nombre).write_text("# x", encoding="utf-8")
    for carpeta in CARPETAS_ESTRUCTURA:
        (proyecto / carpeta).mkdir(parents=True, exist_ok=True)
    for archivo in ARCHIVOS_ESTRUCTURA:
        (proyecto / archivo).write_text("# x", encoding="utf-8")


def test_main_capitulo_completo(tmp_path, monkeypatch):
    monkeypatch.setattr(val_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(config, "ROOT_DIR", tmp_path)
    proyecto = tmp_path / "proyectos" / "main_val"
    cap_dir = proyecto / "arcos" / "001_arco" / "capitulos" / "001_cap"
    cap_dir.mkdir(parents=True)
    _crear_estructura_minima(proyecto)
    (cap_dir / "resumen_capitulo.md").write_text("# Resumen", encoding="utf-8")
    (cap_dir / "borrador.md").write_text("# Capítulo\n\n—Hola.", encoding="utf-8")
    val_mod.main(["--proyecto", "main_val", "--arco", "001_arco", "--capitulo", "001_cap"])


def test_validar_capitulo_completo(tmp_path, monkeypatch):
    monkeypatch.setattr(val_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(config, "ROOT_DIR", tmp_path)
    proyecto = tmp_path / "proyectos" / "test_val"
    cap_dir = proyecto / "arcos" / "001_arco" / "capitulos" / "001_cap"
    cap_dir.mkdir(parents=True)
    _crear_estructura_minima(proyecto)
    (cap_dir / "resumen_capitulo.md").write_text("# Resumen", encoding="utf-8")
    (cap_dir / "borrador.md").write_text("# Capítulo\n\n—Hola.", encoding="utf-8")
    validador = ValidadorMorgenstern()
    assert validador.validar_capitulo("test_val", "001_arco", "001_cap")
