"""Tests de auditoría: rendimiento en caliente (ContextShield y caché de esquemas)."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from herramientas.services.context_shield import (
    ContextShield,
    ContextTier,
    _contar_tokens_texto,
)
from herramientas.services.work_schema import (
    DEFAULT_SCHEMA,
    WORK_SCHEMAS,
    _cache_esquemas,
    cargar_esquema_proyecto,
)


def _proteger_texto_referencia(shield: ContextShield, texto: str) -> str:
    """Implementación legacy O(n²) usada como oráculo de corrección."""
    if _contar_tokens_texto(texto) <= shield.umbral:
        return texto
    lineas = texto.split("\n")
    while lineas and _contar_tokens_texto("\n".join(lineas)) > shield.umbral:
        lineas.pop(0)
    if not lineas:
        return texto[: shield.umbral * 4]
    cabecera = "[...contenido anterior truncado por límite de contexto...]\n\n"
    return cabecera + "\n".join(lineas)


@pytest.mark.parametrize("n_lineas", [1, 5, 40, 200])
def test_proteger_texto_identico_a_referencia(n_lineas: int) -> None:
    shield = ContextShield(modelo="mock", max_tokens_modelo=60)
    texto = "\n".join(f"Línea {i} con contenido narrativo de prueba." for i in range(n_lineas))
    assert shield.proteger_texto(texto) == _proteger_texto_referencia(shield, texto)


def test_proteger_texto_identico_con_espacios_finales() -> None:
    """Los espacios al final de línea ejercitan fusiones BPE entre líneas."""
    shield = ContextShield(modelo="mock", max_tokens_modelo=60)
    texto = "\n".join(f"Línea {i} con contenido  " for i in range(80))
    assert shield.proteger_texto(texto) == _proteger_texto_referencia(shield, texto)


def test_proteger_texto_bajo_umbral_no_modifica() -> None:
    shield = ContextShield(modelo="mock", max_tokens_modelo=1000)
    texto = "Texto corto."
    assert shield.proteger_texto(texto) == texto


def test_proteger_texto_inmutable_no_trunca() -> None:
    shield = ContextShield(modelo="mock", max_tokens_modelo=10)
    texto = "contenido " * 500
    assert shield.proteger_texto(texto, tier=ContextTier.IMMUTABLE) == texto


def test_esquema_cachea_por_proyecto(tmp_path: Path) -> None:
    _cache_esquemas.clear()
    esquema1 = cargar_esquema_proyecto("test_ip", root_dir=tmp_path)
    esquema2 = cargar_esquema_proyecto("test_ip", root_dir=tmp_path)
    assert esquema1 is esquema2  # cache hit: no relee config_proyecto.md
    assert esquema1 is DEFAULT_SCHEMA


def test_esquema_cache_invalida_por_mtime(tmp_path: Path) -> None:
    _cache_esquemas.clear()
    ruta = tmp_path / "proyectos" / "test_ip"
    ruta.mkdir(parents=True)
    config = ruta / "config_proyecto.md"
    config.write_text("- **Esquema estructural:** novela\n", encoding="utf-8")
    assert cargar_esquema_proyecto("test_ip", root_dir=tmp_path) is WORK_SCHEMAS["novela"]

    config.write_text("- **Esquema estructural:** manual_tecnico\n", encoding="utf-8")
    # Fuerza un mtime distinto por si la granularidad del FS es gruesa.
    nuevo_mtime = config.stat().st_mtime + 2
    os.utime(config, (nuevo_mtime, nuevo_mtime))
    esquema = cargar_esquema_proyecto("test_ip", root_dir=tmp_path)
    assert esquema is WORK_SCHEMAS["manual_tecnico"]
