"""Ejecución de la herramienta `compile_verify`."""

from __future__ import annotations

import asyncio
import tempfile
from pathlib import Path
from typing import Any


async def tool_compile_verify(
    proyecto: str,
    *slugs: str,
) -> dict[str, Any]:
    """Intenta compilar la obra o un nivel hoja a un archivo temporal para verificar errores.

    Args:
        proyecto: Slug del proyecto activo.
        *slugs: Filtro opcional con los slugs del nivel hoja a compilar.

    Returns:
        Dict con 'valido' y 'mensaje'/'error'.
    """
    from herramientas.compilador import CompiladorEPUB

    def _compilar_en_hilo(out_file: Path) -> None:
        kwargs: dict[str, Any] = {"proyecto": proyecto, "titulo": proyecto, "autor": "MORGENSTERN"}
        if slugs:
            kwargs["slugs"] = slugs
        compilador = CompiladorEPUB(**kwargs)
        compilador.compilar(out_file)

    try:
        with tempfile.TemporaryDirectory() as tmpdir:
            out_path = Path(tmpdir) / "verify.epub"
            await asyncio.to_thread(_compilar_en_hilo, out_path)
        return {
            "valido": True,
            "mensaje": "Compilación completada correctamente sin errores.",
        }
    except Exception as exc:
        return {"valido": False, "error": f"Fallo al compilar: {exc}"}
