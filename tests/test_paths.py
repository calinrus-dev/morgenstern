"""Tests para las rutas centralizadas de MORGENSTERN."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from herramientas.paths import (
    ruta_cache_audio,
    ruta_estado_vuelo,
    ruta_manifest_memoria,
    ruta_memoria,
    ruta_snapshot_aplicacion,
    ruta_tareas,
)


@pytest.mark.parametrize(
    ("helper", "args", "esperado"),
    [
        (ruta_memoria, ("test_ip",), "proyectos/test_ip/.agentes/memoria"),
        (
            ruta_tareas,
            ("test_ip",),
            "proyectos/test_ip/.agentes/memoria/tareas.jsonl",
        ),
        (
            ruta_estado_vuelo,
            ("test_ip",),
            "proyectos/test_ip/.agentes/memoria/estado_vuelo.json",
        ),
        (
            ruta_snapshot_aplicacion,
            ("test_ip", "t_123"),
            "proyectos/test_ip/.agentes/memoria/snapshots/t_123",
        ),
        (
            ruta_manifest_memoria,
            ("test_ip",),
            "proyectos/test_ip/.agentes/memoria/manifest.json",
        ),
        (ruta_cache_audio, (), "cache/audio"),
    ],
)
def test_helpers_ruta_resuelven_correctamente(
    helper: Callable[..., Any],
    args: tuple[Any, ...],
    esperado: str,
    tmp_path: Path,
) -> None:
    assert helper(*args) == tmp_path / esperado
