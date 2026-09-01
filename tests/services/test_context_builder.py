"""Tests para ContextBuilder."""

from __future__ import annotations

from pathlib import Path

import pytest

from herramientas import config as config_mod
from herramientas import paths as paths_mod
from herramientas.services import ContextBuilder


@pytest.fixture
def tmp_proyecto(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Crea un proyecto completo con los archivos de contexto."""
    monkeypatch.setattr(config_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(config_mod, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
    base = tmp_path / "proyectos" / "demo"
    cap_dir = base / "arcos" / "001_arc" / "capitulos" / "001_cap"
    cap_dir.mkdir(parents=True)
    for subpath in (
        "mundo/setting/genero.md",
        "mundo/setting/tono.md",
        "mundo/setting/reglas_del_mundo.md",
        "mundo/setting/tecnologia_o_magia.md",
        "mundo/eventos_pasivos.md",
        "mundo/sistemas/magia_dura.md",
        "mundo/sistemas/poderes.md",
        "mundo/sistemas/limites.md",
        "mundo/geografia/facciones.md",
        "mundo/geografia/mapa/regiones.md",
        "mundo/geografia/mapa/ciudades.md",
        "mundo/geografia/mapa/rutas_y_lugares.md",
        "config_proyecto.md",
        "tension/curva_maestra.md",
        "linea_temporal/cronologia.md",
    ):
        (base / subpath).parent.mkdir(parents=True, exist_ok=True)
        (base / subpath).write_text(f"# {subpath}", encoding="utf-8")
    (base / "arcos" / "001_arc").mkdir(parents=True, exist_ok=True)
    (base / "arcos" / "001_arc" / "resumen_arco.md").write_text("# Resumen", encoding="utf-8")
    (base / "arcos" / "001_arc" / "curva_tension.md").write_text("# Curva", encoding="utf-8")
    (base / "arcos" / "001_arc" / "objetivos.md").write_text("# Objetivos", encoding="utf-8")
    (cap_dir / "resumen_capitulo.md").write_text("# Resumen cap", encoding="utf-8")
    (cap_dir / "borrador.md").write_text("# Borrador\n\nVlad habló.", encoding="utf-8")
    return base


@pytest.fixture
def tmp_proyecto_minimal(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    """Crea un proyecto mínimo con los archivos de contexto."""
    monkeypatch.setattr(paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
    slug = "test_ctx"
    base = tmp_path / "proyectos" / slug
    for subpath in (
        "mundo/setting/genero.md",
        "mundo/setting/tono.md",
        "mundo/setting/reglas_del_mundo.md",
        "config_proyecto.md",
        "tension/curva_maestra.md",
        "linea_temporal/cronologia.md",
    ):
        ruta = base / subpath
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text(f"Contenido de {ruta.name}", encoding="utf-8")

    cap_dir = base / "arcos" / "001_arco" / "capitulos" / "001_cap"
    cap_dir.mkdir(parents=True)
    (cap_dir / "borrador.md").write_text("Borrador inicial.", encoding="utf-8")
    (cap_dir / "resumen_capitulo.md").write_text("Resumen del capítulo.", encoding="utf-8")
    (base / "arcos" / "001_arco" / "resumen_arco.md").write_text(
        "Resumen del arco.", encoding="utf-8"
    )
    return slug


def test_construir_contexto_contiene_secciones(tmp_proyecto_minimal: str) -> None:
    contexto = ContextBuilder(tmp_proyecto_minimal).construir("001_arco", "001_cap")
    assert "[CAPA_INMUTABLE]" in contexto
    assert "[CONFIGURACION_DEL_PROYECTO]" in contexto
    assert "[CAPA_DINAMICA_MACRO]" in contexto
    assert "[CAPA_ARCO]" in contexto
    assert "[CAPA_CAPITULO]" in contexto
    assert "[CAPA_TRABAJO]" in contexto
    assert "Borrador inicial." in contexto


def test_construir_contexto_sin_borrador(tmp_proyecto_minimal: str) -> None:
    contexto = ContextBuilder(tmp_proyecto_minimal).construir(
        "001_arco", "001_cap", incluir_borrador=False
    )
    assert "[CAPA_TRABAJO]" in contexto
    assert "Borrador inicial." not in contexto


def test_construir_proyecto_inexistente() -> None:
    with pytest.raises(FileNotFoundError, match="No existe el proyecto"):
        ContextBuilder("no_existe").construir("001_arco", "001_cap")


def test_construir_contexto_manual_tecnico(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
    slug = "manual_ctx"
    base = tmp_path / "proyectos" / slug
    base.mkdir(parents=True, exist_ok=True)
    config_text = "- **Tipo de obra:** manual_tecnico\n"
    (base / "config_proyecto.md").write_text(config_text, encoding="utf-8")
    parte = base / "partes" / "001_intro"
    parte.mkdir(parents=True)
    (parte / "resumen_parte.md").write_text("Resumen parte.", encoding="utf-8")
    (parte / "objetivos.md").write_text("Objetivos.", encoding="utf-8")
    (parte / "capitulos").mkdir(parents=True, exist_ok=True)
    cap = parte / "capitulos" / "001_cap"
    cap.mkdir(parents=True)
    (cap / "borrador.md").write_text("Borrador técnico.", encoding="utf-8")
    (cap / "resumen_capitulo.md").write_text("Resumen capítulo.", encoding="utf-8")

    contexto = ContextBuilder(slug).construir("001_intro", "001_cap")
    assert "[CAPA_INMUTABLE]" not in contexto
    assert "[CAPA_PARTE]" in contexto
    assert "[CAPA_CAPITULO]" in contexto
    assert "Borrador técnico." in contexto


def test_construir_completo_incluye_contenido(tmp_proyecto: Path) -> None:
    builder = ContextBuilder("demo")
    ctx = builder.construir("001_arc", "001_cap")
    assert "[CAPA_INMUTABLE]" in ctx
    assert "[CONFIGURACION_DEL_PROYECTO]" in ctx
    assert "Vlad" in ctx


def test_construir_sin_borrador_excluye_texto(tmp_proyecto: Path) -> None:
    builder = ContextBuilder("demo")
    ctx = builder.construir("001_arc", "001_cap", incluir_borrador=False)
    assert "[CAPA_TRABAJO]" in ctx
    assert "Vlad" not in ctx


def test_construir_cachea_capa_inmutable(tmp_proyecto: Path) -> None:
    """Dos construcciones seguidas deben devolver el mismo contexto inmutable."""
    builder = ContextBuilder("demo")
    ctx1 = builder.construir("001_arc", "001_cap", incluir_borrador=False)
    ctx2 = builder.construir("001_arc", "001_cap", incluir_borrador=False)
    assert ctx1 == ctx2


def test_construir_filtra_personajes_por_alias(tmp_proyecto: Path) -> None:
    pj_dir = tmp_proyecto / "personajes" / "001_vlad_tepes"
    pj_dir.mkdir(parents=True)
    (pj_dir / "ficha.md").write_text(
        "---\naliases: [El Príncipe, Drácula]\n---\n# Vlad Tepes", encoding="utf-8"
    )

    cap_dir = tmp_proyecto / "arcos" / "001_arc" / "capitulos" / "001_cap"
    (cap_dir / "borrador.md").write_text(
        "El Príncipe caminó por el bosque.", encoding="utf-8"
    )

    ctx = ContextBuilder("demo").construir("001_arc", "001_cap")
    assert "Vlad Tepes" in ctx
