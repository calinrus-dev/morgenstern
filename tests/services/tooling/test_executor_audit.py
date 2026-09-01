"""Tests para el executor de la herramienta `audit`."""

from __future__ import annotations

from pathlib import Path

import pytest

from herramientas import paths as paths_mod
from herramientas import validadores as val_mod
from herramientas.services.tooling.executor_audit import tool_audit


def _texto_bueno(palabras: int = 900) -> str:
    """Borrador válido: H1, longitud mínima, scene break, cierre y resumen."""
    cuerpo = " ".join(["palabra"] * palabras)
    return (
        "# Capítulo completo\n\n"
        + cuerpo
        + "\n\n***\n\n"
        + cuerpo
        + ".\n\n<!-- RESUMEN_CAPITULO -->\n"
        "- **Posición en el arco:** 1\n"
    )


_TEXTO_MALO = "# Capítulo\n\n-Hola, dijo Vlad con guión corto.\n"


@pytest.fixture
def proyecto_tmp(tmp_path: Path, monkeypatch) -> str:
    """Proyecto mínimo SIN estructura global completa (sin mundo/, tensión...)."""
    monkeypatch.setattr(paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
    monkeypatch.setattr(val_mod, "ROOT_DIR", tmp_path)
    proyecto = "audit_ip"
    cap_dir = (
        tmp_path / "proyectos" / proyecto / "arcos" / "001_arco" / "capitulos" / "001_cap"
    )
    cap_dir.mkdir(parents=True)
    (tmp_path / "proyectos" / proyecto / "config_proyecto.md").write_text(
        "# x", encoding="utf-8"
    )
    return proyecto


def _cap_dir(proyecto: str) -> Path:
    return (
        paths_mod.ruta_proyecto(proyecto)
        / "arcos"
        / "001_arco"
        / "capitulos"
        / "001_cap"
    )


@pytest.mark.asyncio
async def test_audit_con_contenido_valida_staging_y_no_disco(proyecto_tmp):
    """Disco 'malo' + staging 'bueno': la auditoría aprueba el contenido pasado."""
    cap_dir = _cap_dir(proyecto_tmp)
    # Estado previo en disco inválido: guión corto y sin resumen.
    (cap_dir / "borrador.md").write_text(_TEXTO_MALO, encoding="utf-8")

    resultado = await tool_audit(
        proyecto_tmp, "001_arco", "001_cap", contenido=_texto_bueno()
    )

    assert resultado["valido"] is True
    assert resultado["fallos"] == []


@pytest.mark.asyncio
async def test_audit_con_contenido_rechaza_staging_aunque_disco_sea_valido(proyecto_tmp):
    """Disco 'bueno' + staging 'malo': la auditoría rechaza el contenido pasado."""
    cap_dir = _cap_dir(proyecto_tmp)
    (cap_dir / "borrador.md").write_text(_texto_bueno(), encoding="utf-8")
    (cap_dir / "resumen_capitulo.md").write_text("# Resumen", encoding="utf-8")

    resultado = await tool_audit(
        proyecto_tmp, "001_arco", "001_cap", contenido=_TEXTO_MALO
    )

    assert resultado["valido"] is False
    assert any("guión" in fallo for fallo in resultado["fallos"])
    assert any("corto" in fallo.lower() for fallo in resultado["fallos"])


@pytest.mark.asyncio
async def test_audit_con_contenido_no_revalida_estructura_global(proyecto_tmp):
    """La estructura global incompleta no rechaza la auditoría de una tarea."""
    # El fixture no crea mundo/, tension/, linea_temporal/...: la estructura
    # global es inválida, pero con contenido la validación se limita al nivel.
    resultado = await tool_audit(
        proyecto_tmp, "001_arco", "001_cap", contenido=_texto_bueno()
    )

    assert resultado["valido"] is True
    assert not any("estructura" in fallo for fallo in resultado["fallos"])


@pytest.mark.asyncio
async def test_audit_sin_contenido_mantiene_comportamiento_sobre_disco(proyecto_tmp):
    """Compatibilidad: sin contenido se valida el disco y la estructura global."""
    cap_dir = _cap_dir(proyecto_tmp)
    (cap_dir / "borrador.md").write_text(_TEXTO_MALO, encoding="utf-8")

    resultado = await tool_audit(proyecto_tmp, "001_arco", "001_cap")

    assert resultado["valido"] is False
    # Fallan tanto el contenido del disco como la estructura global ausente.
    assert any("guión" in fallo for fallo in resultado["fallos"])
    assert any("estructura" in fallo for fallo in resultado["fallos"])
