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
