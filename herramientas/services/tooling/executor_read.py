"""Ejecución de la herramienta `read`."""

from __future__ import annotations

from pathlib import Path

from herramientas.services.tooling.security import (
    MAX_READ_BYTES,
    resolver_ruta_lectura,
)


def tool_read(ruta_raw: str, ruta_proyecto: Path) -> str:
    """Lee un archivo del proyecto activo con límites de seguridad.

    Args:
        ruta_raw: Ruta relativa al proyecto.
        ruta_proyecto: Directorio raíz del proyecto activo.

    Returns:
        Contenido del archivo o mensaje de error descriptivo.
    """
    ruta = resolver_ruta_lectura(ruta_raw, ruta_proyecto)
    if not ruta.exists():
        return f"Error: el archivo no existe: {ruta_raw}"
    if not ruta.is_file():
        return f"Error: la ruta no es un archivo: {ruta_raw}"

    try:
        contenido = ruta.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return "Error: no se pudo decodificar el archivo como texto."

    if len(contenido.encode("utf-8")) > MAX_READ_BYTES:
        truncado = contenido.encode("utf-8")[:MAX_READ_BYTES].decode(
            "utf-8", errors="ignore"
        )
        return truncado + "\n\n[truncado por límite de seguridad]"
    return contenido
