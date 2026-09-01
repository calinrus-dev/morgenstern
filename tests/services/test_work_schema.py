"""Tests para WorkSchema y carga de esquemas de proyecto."""

from __future__ import annotations

import pytest

from herramientas.services import (
    DEFAULT_SCHEMA,
    WORK_SCHEMAS,
    cargar_esquema_proyecto,
    listar_esquemas,
    prompt_key_para_esquema,
)


def test_default_schema_is_novela():
    assert DEFAULT_SCHEMA.slug == "novela"
    assert DEFAULT_SCHEMA.dominio == "ficcion"
    assert DEFAULT_SCHEMA.tiene_personajes is True


def test_built_in_schemas_cover_expected_slugs():
    slugs = {
        "novela",
        "saga",
        "manual_tecnico",
        "ensayo",
        "divulgacion",
        "libro_psicologia",
        "libro_economia",
    }
    assert set(WORK_SCHEMAS) == slugs


@pytest.mark.parametrize("slug", list(WORK_SCHEMAS))
def test_schema_has_leaf_and_root(slug: str):
    schema = WORK_SCHEMAS[slug]
    assert schema.nivel_raiz().slug == schema.niveles[0].slug
    assert schema.nivel_hoja().slug == schema.niveles[-1].slug


def test_novela_levels():
    novela = WORK_SCHEMAS["novela"]
    assert [n.slug for n in novela.niveles] == ["arco", "capitulo"]
    assert novela.niveles[0].carpeta_hijos == "capitulos"
    assert novela.niveles[1].carpeta_hijos is None


def test_manual_tecnico_no_characters():
    manual = WORK_SCHEMAS["manual_tecnico"]
    assert manual.tiene_personajes is False
    assert manual.tiene_tension is False
    assert manual.prompt_suffix == "manual_tecnico"


def test_listar_esquemas():
    schemas = listar_esquemas()
    assert isinstance(schemas, list)
    assert set(schemas) == set(WORK_SCHEMAS)


def test_prompt_key_para_esquema_novela():
    assert prompt_key_para_esquema("redactor", WORK_SCHEMAS["novela"]) == "redactor"


def test_prompt_key_para_esquema_manual():
    assert (
        prompt_key_para_esquema("redactor", WORK_SCHEMAS["manual_tecnico"])
        == "redactor_manual_tecnico"
    )


def test_ruta_nivel_construye_paths(tmp_path):
    novela = WORK_SCHEMAS["novela"]
    ruta = novela.ruta_nivel("mi_obra", "001_arco", "001_capitulo", root_dir=tmp_path)
    assert ruta == (
        tmp_path
        / "proyectos"
        / "mi_obra"
        / "arcos"
        / "001_arco"
        / "capitulos"
        / "001_capitulo"
    )


def test_ruta_nivel_rechaza_profundidad_excesiva(tmp_path):
    novela = WORK_SCHEMAS["novela"]
    with pytest.raises(ValueError):
        novela.ruta_nivel("mi_obra", "001_arco", "001_capitulo", "extra", root_dir=tmp_path)


def test_cargar_esquema_proyecto_sin_config_devuelve_default(tmp_path):
    assert cargar_esquema_proyecto("inexistente", root_dir=tmp_path) == DEFAULT_SCHEMA


def test_cargar_esquema_proyecto_lee_tipo_de_obra(tmp_path):
    proyecto = tmp_path / "proyectos" / "manual"
    proyecto.mkdir(parents=True)
    (proyecto / "config_proyecto.md").write_text(
        "# Config\n\n- **Tipo de obra:** manual_tecnico\n", encoding="utf-8"
    )
    schema = cargar_esquema_proyecto("manual", root_dir=tmp_path)
    assert schema.slug == "manual_tecnico"


def test_cargar_esquema_proyecto_tipo_desconocido_usa_default(tmp_path):
    proyecto = tmp_path / "proyectos" / "raro"
    proyecto.mkdir(parents=True)
    (proyecto / "config_proyecto.md").write_text(
        "# Config\n\n- **Tipo de obra:** desconocido\n", encoding="utf-8"
    )
    schema = cargar_esquema_proyecto("raro", root_dir=tmp_path)
    assert schema == DEFAULT_SCHEMA
