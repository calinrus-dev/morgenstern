"""Tests del Semantic Canon Guard (Fase 4)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from herramientas import bricks
from herramientas.doctor import check_canon
from herramientas.services import CanonGuard, CanonIndex, preauditar_capitulo


@pytest.fixture
def proyecto_canon(tmp_path: Path) -> Path:
    """Crea un proyecto mínimo con lore, personajes y cronología."""
    root = tmp_path
    proyecto = root / "proyectos" / "fantasia"
    (proyecto / "mundo").mkdir(parents=True)
    (proyecto / "personajes" / "001_kael").mkdir(parents=True)
    (proyecto / "linea_temporal").mkdir(parents=True)

    (proyecto / "mundo" / "lugares.md").write_text(
        "# Lugares\n\n"
        "## Torre de Cristal\n"
        "La Torre de Cristal fue destruida durante la Guerra de las Llamas. "
        "Sus ruinas yacen en el norte.\n\n"
        "## Valle de Sombras\n"
        "El valle está selado por magia antigua y es inalcanzable para los vivos.\n",
        encoding="utf-8",
    )

    (proyecto / "personajes" / "001_kael" / "ficha.md").write_text(
        "# Kael\n\n- Nombre: Kael Vorth\n- Estado: Muerto\nKael murió defendiendo la torre.\n",
        encoding="utf-8",
    )

    (proyecto / "linea_temporal" / "cronologia.md").write_text(
        "# Cronología\n\n"
        "- 1234: La Caída de Axtur\n"
        "- 1235: El Pacto de Sangre\n\n"
        "## Reglas mágicas\n"
        "- Regla mágica: Está prohibido usar la magia de sangre.\n"
        "- Regla: Nadie puede conjurar fuego eterno sin sacrificio.\n",
        encoding="utf-8",
    )

    return root


@pytest.fixture
def borrador_violador() -> str:
    return (
        "Era una mañana fría cuando Kael caminó hacia la Torre de Cristal. "
        "Llegó a la torre y habló con los guardianes. "
        "En el año 1236, la Caída de Axtur tuvo lugar, cambiando el destino del mundo. "
        "Kael usó la magia de sangre para abrir el sello del Valle de Sombras. "
        "Finalmente, conjuró fuego eterno sin derramar una sola lágrima."
    )


def test_canon_index_parsea_fuentes(proyecto_canon: Path) -> None:
    indice = CanonIndex("fantasia", root_dir=proyecto_canon)

    assert "torre de cristal" in indice.lugares
    assert indice.lugares["torre de cristal"]["destruido"] is True
    assert indice.lugares["valle de sombras"]["inalcanzable"] is True

    assert "kael vorth" in indice.personajes
    assert indice.personajes["kael vorth"]["estado"] == "muerto"

    assert indice.eventos_por_anio["1234"] == ["La Caída de Axtur"]
    assert indice.eventos_por_anio["1235"] == ["El Pacto de Sangre"]
    assert indice.anios_por_evento["la caída de axtur"] == "1234"

    assert any(r["prohibida"] for r in indice.reglas)


def test_ficha_bricks_reconoce_nombre_completo_y_alias(tmp_path: Path) -> None:
    bricks.init_proyecto("ficcion")
    carpeta = bricks.crear_personaje("ficcion", "Ana Prueba", aliases="Sol, Luz-Gélida")
    ficha = carpeta / "ficha.md"
    ficha.write_text(
        ficha.read_text(encoding="utf-8") + "\n- **Estado:** Fallecida\n",
        encoding="utf-8",
    )
    indice = CanonIndex("ficcion", root_dir=tmp_path)
    personaje = indice.personajes["ana prueba"]
    assert personaje["aliases"] == ["sol", "luzgélida"]
    assert personaje["estado"] == "muerto"

    guard = CanonGuard(indice)
    for texto in ("Ana Prueba corre.", "Sol corre.", "Luz-Gélida corre."):
        fallo, = guard.auditar(texto).fallos
        assert fallo.tipo == "personaje"
        assert fallo.fuente.endswith("/ficha.md")
    assert guard.auditar("El soldado corre.").ok


def test_ficha_legacy_infiere_muerte_solo_para_su_titular(proyecto_canon: Path) -> None:
    ficha = proyecto_canon / "proyectos/fantasia/personajes/001_kael/ficha.md"
    ficha.write_text(
        "- Nombre - Kael Vorth\n- Alias: Peregrino\nBeto murió en la guerra.\n",
        encoding="utf-8",
    )
    indice = CanonIndex("fantasia", root_dir=proyecto_canon)
    assert "estado" not in indice.personajes["kael vorth"]

    with ficha.open("a", encoding="utf-8") as archivo:
        archivo.write("Peregrino murió defendiendo la torre.\n")
    indice = CanonIndex("fantasia", root_dir=proyecto_canon)
    assert indice.personajes["kael vorth"]["estado"] == "muerto"
    assert not CanonGuard(indice).auditar("Kael corre.").ok


def test_canon_guard_detecta_contradicciones(
    proyecto_canon: Path,
    borrador_violador: str,
) -> None:
    indice = CanonIndex("fantasia", root_dir=proyecto_canon)
    guard = CanonGuard(indice)
    reporte = guard.auditar(borrador_violador)

    assert not reporte.ok
    tipos = {f.tipo for f in reporte.fallos}
    assert "lugar" in tipos
    assert "fecha" in tipos
    assert "regla" in tipos
    assert "personaje" in tipos
    assert len(reporte.fallos) >= 3


def test_preauditar_capitulo(proyecto_canon: Path, borrador_violador: str) -> None:
    reporte = preauditar_capitulo(
        "fantasia",
        "arco_1",
        "cap_1",
        borrador_violador,
        root_dir=proyecto_canon,
    )
    assert not reporte.ok
    assert any(f.tipo == "lugar" for f in reporte.fallos)


def test_canon_guard_acepta_texto_coherente(proyecto_canon: Path) -> None:
    indice = CanonIndex("fantasia", root_dir=proyecto_canon)
    guard = CanonGuard(indice)
    texto = (
        "En 1234, la Caída de Axtur marcó el fin de una era. "
        "La Torre de Cristal yace en ruinas. "
        "Kael, muerto desde la guerra, solo aparece en los recuerdos de los supervivientes."
    )
    reporte = guard.auditar(texto)
    assert reporte.ok
    assert not reporte.fallos


def test_canon_index_cachea_y_reconstruye(proyecto_canon: Path) -> None:
    indice = CanonIndex("fantasia", root_dir=proyecto_canon)
    cache_path = indice.cache_path
    assert cache_path.exists()

    data_antes = json.loads(cache_path.read_text(encoding="utf-8"))
    assert data_antes["hashes"]

    # Modificar una fuente fuerza la reconstrucción.
    lugares = proyecto_canon / "proyectos" / "fantasia" / "mundo" / "lugares.md"
    contenido = lugares.read_text(encoding="utf-8")
    lugares.write_text(contenido + "\n\n## Nuevo Reino\nUn lugar nuevo.\n", encoding="utf-8")

    indice2 = CanonIndex("fantasia", root_dir=proyecto_canon)
    assert "nuevo reino" in indice2.lugares


def test_check_canon_en_doctor(proyecto_canon: Path) -> None:
    resultado = check_canon("fantasia", root_dir=proyecto_canon)
    assert resultado.estado == "OK"
    assert "fantasia" in resultado.mensaje
    assert "entradas" in resultado.mensaje


def test_check_canon_sin_proyecto() -> None:
    # Guardar y limpiar variable de entorno para un test determinista.
    var = "MORGENSTERN_PROYECTO_ACTUAL"
    previo = __import__("os").environ.pop(var, None)
    try:
        resultado = check_canon()
        assert resultado.estado == "SKIP"
    finally:
        if previo is not None:
            __import__("os").environ[var] = previo


def test_check_canon_proyecto_vacio(tmp_path: Path) -> None:
    (tmp_path / "proyectos" / "vacio" / "mundo").mkdir(parents=True)
    resultado = check_canon("vacio", root_dir=tmp_path)
    assert resultado.estado == "WARN"
