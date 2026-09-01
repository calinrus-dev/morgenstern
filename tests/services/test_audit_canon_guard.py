"""Tests de auditoría: robustez del CanonGuard.

Cubre:
- Reinicio del "personaje actual" por archivo (sin contaminación cruzada
  entre fichas del dict global multiarchivo).
- Cronología con varios eventos por año y sin colisión entre claves de año
  y nombres de evento.
- Heurística de año en ``_auditar_fechas`` (4 dígitos o precedido de "año")
  para evitar falsos positivos con cualquier cifra de la oración.
- Eliminación de la construcción y caché de ``tripletas``.
"""

from __future__ import annotations

import json
from pathlib import Path

from herramientas.services import CanonGuard, CanonIndex


def _proyecto_base(root: Path) -> Path:
    proyecto = root / "proyectos" / "fantasia"
    (proyecto / "mundo").mkdir(parents=True)
    (proyecto / "linea_temporal").mkdir(parents=True)
    (proyecto / "personajes").mkdir(parents=True)
    return proyecto


def test_estado_no_contamina_entre_fichas(tmp_path: Path) -> None:
    """Un "Estado:" antes de cualquier "Nombre:" no debe asignarse a la
    última ficha del archivo anterior."""
    proyecto = _proyecto_base(tmp_path)
    ficha_ana = proyecto / "personajes" / "001_ana"
    ficha_ana.mkdir()
    (ficha_ana / "ficha.md").write_text(
        "- Nombre: Ana\n- Estado: Viva\n", encoding="utf-8"
    )
    ficha_beto = proyecto / "personajes" / "002_beto"
    ficha_beto.mkdir()
    # "Estado: Muerto" aparece ANTES del primer "Nombre:" de este archivo.
    (ficha_beto / "ficha.md").write_text(
        "- Estado: Muerto\n- Nombre: Beto\n", encoding="utf-8"
    )

    indice = CanonIndex("fantasia", root_dir=tmp_path)

    assert indice.personajes["ana"]["estado"] == "vivo"
    assert "estado" not in indice.personajes["beto"]


def test_muerte_narrada_no_contamina_entre_fichas(tmp_path: Path) -> None:
    proyecto = _proyecto_base(tmp_path)
    ficha_ana = proyecto / "personajes" / "001_ana"
    ficha_ana.mkdir()
    (ficha_ana / "ficha.md").write_text("- Nombre: Ana\n", encoding="utf-8")
    ficha_beto = proyecto / "personajes" / "002_beto"
    ficha_beto.mkdir()
    (ficha_beto / "ficha.md").write_text(
        "Prólogo: alguien murió en la guerra.\n- Nombre: Beto\n",
        encoding="utf-8",
    )

    indice = CanonIndex("fantasia", root_dir=tmp_path)

    assert "estado" not in indice.personajes["ana"]
    assert "estado" not in indice.personajes["beto"]


def test_varios_eventos_por_anio(tmp_path: Path) -> None:
    proyecto = _proyecto_base(tmp_path)
    (proyecto / "linea_temporal" / "cronologia.md").write_text(
        "- 1234: La Caída de Axtur\n- 1234: El Pacto de Ceniza\n",
        encoding="utf-8",
    )

    indice = CanonIndex("fantasia", root_dir=tmp_path)

    assert indice.eventos_por_anio["1234"] == ["La Caída de Axtur", "El Pacto de Ceniza"]
    assert indice.anios_por_evento["la caída de axtur"] == "1234"
    assert indice.anios_por_evento["el pacto de ceniza"] == "1234"


def test_fechas_sin_falso_positivo_con_cifras_arbitrarias(tmp_path: Path) -> None:
    """Una cifra cualquiera de la oración no debe tomarse como año."""
    proyecto = _proyecto_base(tmp_path)
    (proyecto / "linea_temporal" / "cronologia.md").write_text(
        "- 1234: La Caída de Axtur\n", encoding="utf-8"
    )
    indice = CanonIndex("fantasia", root_dir=tmp_path)
    guard = CanonGuard(indice)

    texto = "Kael reunió 50 soldados y recorrió 300 leguas antes de la Caída de Axtur."
    reporte = guard.auditar(texto)
    assert not [f for f in reporte.fallos if f.tipo == "fecha"]


def test_fechas_detecta_anio_incorrecto(tmp_path: Path) -> None:
    proyecto = _proyecto_base(tmp_path)
    (proyecto / "linea_temporal" / "cronologia.md").write_text(
        "- 1234: La Caída de Axtur\n", encoding="utf-8"
    )
    indice = CanonIndex("fantasia", root_dir=tmp_path)
    guard = CanonGuard(indice)

    # Año de 4 dígitos incorrecto.
    reporte = guard.auditar("En 9999 ocurrió la Caída de Axtur.")
    assert any(f.tipo == "fecha" for f in reporte.fallos)

    # Año corto con contexto explícito también cuenta.
    reporte2 = guard.auditar("En el año 999 tuvo lugar la Caída de Axtur.")
    assert any(f.tipo == "fecha" for f in reporte2.fallos)

    # El año canónico no genera falta.
    reporte3 = guard.auditar("En 1234 ocurrió la Caída de Axtur.")
    assert not [f for f in reporte3.fallos if f.tipo == "fecha"]


def test_tripletas_no_se_construyen_ni_cachean(tmp_path: Path) -> None:
    proyecto = _proyecto_base(tmp_path)
    (proyecto / "mundo" / "lore.md").write_text(
        "Axtur es un reino antiguo.\nKael odia a los traidores.\n",
        encoding="utf-8",
    )

    indice = CanonIndex("fantasia", root_dir=tmp_path)

    # El atributo legacy se conserva vacío por compatibilidad.
    assert indice.tripletas == []
    data = json.loads(indice.cache_path.read_text(encoding="utf-8"))
    assert "tripletas" not in data
    assert data["version"] == CanonIndex.CACHE_VERSION


def test_cache_version_antigua_se_descarta(tmp_path: Path) -> None:
    proyecto = _proyecto_base(tmp_path)
    (proyecto / "linea_temporal" / "cronologia.md").write_text(
        "- 1234: La Caída de Axtur\n", encoding="utf-8"
    )
    indice = CanonIndex("fantasia", root_dir=tmp_path)

    # Simulamos una caché v1 (formato antiguo con clave "cronologia").
    data = json.loads(indice.cache_path.read_text(encoding="utf-8"))
    data["version"] = 1
    data["cronologia"] = {"1234": "La Caída de Axtur"}
    indice.cache_path.write_text(json.dumps(data), encoding="utf-8")

    indice2 = CanonIndex("fantasia", root_dir=tmp_path)
    # Se reconstruye desde las fuentes a pesar de la caché antigua.
    assert indice2.eventos_por_anio["1234"] == ["La Caída de Axtur"]
