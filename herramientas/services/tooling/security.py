"""Validaciones de seguridad para la jaula de herramientas.

Toda interacción con el sistema de archivos pasa por aquí antes de ejecutarse.
"""

from __future__ import annotations

from pathlib import Path

from herramientas.services.tooling.errors import ToolSecurityError

MAX_READ_BYTES = 100_000
MAX_STAGING_BYTES = 500_000
PROHIBITED_SUFFIXES = (".env", ".key", ".pem", ".p12", ".pfx")


def resolver_ruta_lectura(ruta_raw: str, ruta_proyecto: Path) -> Path:
    """Resuelve y valida una ruta de lectura dentro del proyecto activo.

    Args:
        ruta_raw: Ruta relativa o absoluta propuesta por el LLM.
        ruta_proyecto: Directorio raíz del proyecto activo.

    Returns:
        Ruta absoluta, normalizada y validada dentro del proyecto.

    Raises:
        ToolSecurityError: Si la ruta está vacía, escapa del proyecto o tiene
            una extensión prohibida.
    """
    if not ruta_raw:
        raise ToolSecurityError("La ruta está vacía.")

    ruta = Path(ruta_raw)
    ruta_resuelta = (
        ruta.resolve() if ruta.is_absolute() else (ruta_proyecto / ruta).resolve()
    )

    proyecto_resuelto = ruta_proyecto.resolve()
    try:
        ruta_resuelta.relative_to(proyecto_resuelto)
    except ValueError as exc:
        raise ToolSecurityError(
            f"Acceso denegado: '{ruta_raw}' queda fuera del proyecto."
        ) from exc

    for sufijo in PROHIBITED_SUFFIXES:
        if ruta_resuelta.name.lower().endswith(sufijo):
            raise ToolSecurityError(f"Tipo de archivo prohibido: '{ruta_raw}'.")

    return ruta_resuelta


def validar_ruta_staging(ruta_texto: Path, ruta_staging_esperada: Path) -> None:
    """Valida que una ruta de staging esté dentro del área de aislamiento.

    Args:
        ruta_texto: Ruta absoluta del archivo de texto en staging.
        ruta_staging_esperada: Directorio raíz de staging del proyecto.

    Raises:
        ToolSecurityError: Si la ruta escapa del staging permitido.
    """
    try:
        ruta_texto.relative_to(ruta_staging_esperada)
    except ValueError as exc:
        raise ToolSecurityError(
            f"La ruta de staging '{ruta_texto}' no está dentro de '{ruta_staging_esperada}'."
        ) from exc


def validar_tamano_staging(contenido: str, max_bytes: int = MAX_STAGING_BYTES) -> None:
    """Valida que el contenido a escribir en staging no exceda el límite.

    Args:
        contenido: Texto a validar.
        max_bytes: Límite de bytes permitido.

    Raises:
        ToolRegistryError: Si el contenido excede el tamaño máximo.
    """
    from herramientas.services.tooling.errors import ToolRegistryError

    if len(contenido.encode("utf-8")) > max_bytes:
        raise ToolRegistryError("El contenido excede el tamaño máximo permitido.")
