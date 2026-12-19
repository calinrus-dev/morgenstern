import pytest

from herramientas import bricks


def _fake_prompt_opciones(_mensaje: str, opciones: list):
    return opciones[0]


def test_init_interactivo_recolecta_valores(monkeypatch):
    entradas = iter(["mi_obra", "Mi Obra", "steampunk"])
    monkeypatch.setattr("builtins.input", lambda _prompt: next(entradas))
    monkeypatch.setattr(bricks.setup_assistant, "prompt_opciones", _fake_prompt_opciones)

    valores = bricks._init_interactivo()
    assert valores["slug"] == "mi_obra"
    assert valores["nombre"] == "Mi Obra"
    assert valores["subgenero"] == "steampunk"
    assert valores["genero"] == bricks.GENEROS[0][1]
    assert valores["estilo"] == bricks.ESTILOS[0][1]
    assert valores["tono"] == bricks.TONOS[0][1]
    assert valores["pov"] == bricks.POVS[0][1]
    assert valores["publico"] == bricks.PUBLICOS[0][1]
    assert valores["longitud"] == bricks.LONGITUDES[0][1]


def test_init_proyecto_crea_estructura_base(tmp_path, monkeypatch):
    monkeypatch.setattr(bricks, "ROOT_DIR", tmp_path)
    ruta = bricks.init_proyecto(
        slug="test_init",
        nombre="Proyecto de Test",
        genero="terror",
        tono="opresivo",
    )
    assert ruta.exists()
    assert (ruta / "config_proyecto.md").exists()
    assert (ruta / "mundo" / "setting" / "genero.md").exists()
    assert (ruta / "tension" / "curva_maestra.md").exists()
    assert (ruta / "arcos").exists()
    assert (ruta / "personajes").exists()


def test_crear_arco_con_prefijo_numerico(tmp_path, monkeypatch):
    monkeypatch.setattr(bricks, "ROOT_DIR", tmp_path)
    bricks.init_proyecto(slug="test_arco")
    ruta_arco = bricks.crear_arco(
        proyecto="test_arco",
        slug="genesis",
        titulo="El Génesis",
        tipo_arco="setup",
    )
    assert ruta_arco.name.startswith("001_")
    assert (ruta_arco / "resumen_arco.md").exists()
    assert (ruta_arco / "curva_tension.md").exists()
    assert (ruta_arco / "capitulos").exists()


def test_crear_capitulo_con_prefijo_numerico(tmp_path, monkeypatch):
    monkeypatch.setattr(bricks, "ROOT_DIR", tmp_path)
    bricks.init_proyecto(slug="test_cap")
    bricks.crear_arco(proyecto="test_cap", slug="genesis", titulo="Génesis")
    ruta_cap = bricks.crear_capitulo(
        proyecto="test_cap",
        arco="001_genesis",
        slug="despertar",
        titulo="El Despertar",
        tension=4,
    )
    assert ruta_cap.name.startswith("001_")
    assert (ruta_cap / "borrador.md").exists()
    assert (ruta_cap / "resumen_capitulo.md").exists()
    assert (ruta_cap / "metrica_tension.json").exists()


def test_crear_personaje_genera_ficha_modular(tmp_path, monkeypatch):
    monkeypatch.setattr(bricks, "ROOT_DIR", tmp_path)
    bricks.init_proyecto(slug="test_pj")
    ruta_pj = bricks.crear_personaje(
        proyecto="test_pj",
        nombre="Vlad Tenebris",
        rol="protagonista",
        edad="27",
        esencia="Oscuridad",
    )
    ficha = ruta_pj / "ficha.md"
    assert ficha.exists()
    contenido = ficha.read_text(encoding="utf-8")
    assert "## IDENTIDAD" in contenido
    assert "## APARIENCIA FISICA" in contenido
    assert "## PSIQUE Y PERSONALIDAD" in contenido
    assert "Vlad Tenebris" in contenido
    assert "Oscuridad" in contenido


def test_creacion_con_prefijo_conserva_los_documentos_existentes(tmp_path, monkeypatch):
    monkeypatch.setattr(bricks, "ROOT_DIR", tmp_path)
    slug = "test_colision"
    bricks.init_proyecto(slug=slug)
    character = bricks.crear_personaje(slug, nombre="Ana")
    arc = bricks.crear_arco(slug, titulo="Llegada")
    chapter = bricks.crear_capitulo(slug, arc.name, titulo="El umbral")
    files = [character / "ficha.md", character / "evolucion.md", chapter / "borrador.md"]
    for file in files:
        file.write_text(f"Notas originales: {file.name}", encoding="utf-8")

    with pytest.raises(FileExistsError, match="ya existe"):
        bricks.crear_personaje(slug, nombre="001 Ana")
    with pytest.raises(FileExistsError, match="ya existe"):
        bricks.crear_capitulo(slug, arc.name, titulo="001 El umbral")

    for file in files:
        assert file.read_text(encoding="utf-8") == f"Notas originales: {file.name}"


def test_creacion_valida_la_longitud_del_identificador_con_prefijo(tmp_path, monkeypatch):
    monkeypatch.setattr(bricks, "ROOT_DIR", tmp_path)
    project = bricks.init_proyecto(slug="test_longitud")
    title = "a" * 99

    with pytest.raises(ValueError, match="excede 100 caracteres"):
        bricks.crear_personaje(project.name, nombre=title)
    with pytest.raises(ValueError, match="excede 100 caracteres"):
        bricks.crear_arco(project.name, titulo=title)

    assert not list((project / "personajes").iterdir())
    assert not list((project / "arcos").iterdir())


def test_init_proyecto_manual_tecnico_no_crea_mundo(tmp_path, monkeypatch):
    monkeypatch.setattr(bricks, "ROOT_DIR", tmp_path)
    ruta = bricks.init_proyecto(
        slug="manual_test",
        tipo_obra="manual_tecnico",
    )
    assert ruta.exists()
    assert (ruta / "config_proyecto.md").exists()
    assert (ruta / "partes").exists()
    assert not (ruta / "mundo").exists()
    assert not (ruta / "personajes").exists()


def test_crear_parte_en_manual_tecnico(tmp_path, monkeypatch):
    monkeypatch.setattr(bricks, "ROOT_DIR", tmp_path)
    bricks.init_proyecto(slug="manual_test", tipo_obra="manual_tecnico")
    ruta_parte = bricks.crear_parte(
        proyecto="manual_test",
        slug="introduccion",
        titulo="Introducción",
    )
    assert ruta_parte.name.startswith("001_")
    assert (ruta_parte / "resumen_parte.md").exists()
    assert (ruta_parte / "capitulos").exists()


def test_crear_capitulo_tecnico_sin_metrica_tension(tmp_path, monkeypatch):
    monkeypatch.setattr(bricks, "ROOT_DIR", tmp_path)
    bricks.init_proyecto(slug="manual_test", tipo_obra="manual_tecnico")
    ruta_parte = bricks.crear_parte(proyecto="manual_test", slug="intro", titulo="Intro")
    ruta_cap = bricks.crear_nivel(
        "manual_test",
        ruta_parte.name,
        slug="cap_1",
        titulo="Capítulo 1",
    )
    assert (ruta_cap / "borrador.md").exists()
    assert (ruta_cap / "resumen_capitulo.md").exists()
    assert not (ruta_cap / "metrica_tension.json").exists()


def test_crear_saga_con_tomo(tmp_path, monkeypatch):
    monkeypatch.setattr(bricks, "ROOT_DIR", tmp_path)
    bricks.init_proyecto(slug="saga_test", tipo_obra="saga")
    ruta_tomo = bricks.crear_tomo(proyecto="saga_test", slug="tomo_1", titulo="Tomo I")
    assert (tmp_path / "proyectos" / "saga_test" / "tomos" / ruta_tomo.name).exists()
    assert (ruta_tomo / "resumen_tomo.md").exists()


def test_prefixed_name_respeta_prefijo_existente(tmp_path):
    nombre = bricks._prefixed_name(tmp_path, "005_mi_slug")
    assert nombre == "005_mi_slug"


def test_prefixed_name_genera_prefijo_si_no_existe(tmp_path):
    nombre = bricks._prefixed_name(tmp_path, "mi_slug")
    assert nombre == "001_mi_slug"
