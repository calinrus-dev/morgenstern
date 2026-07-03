"""Validadores de inputs reutilizables para MORGENSTERN."""

from __future__ import annotations

import re
import urllib.parse
from pathlib import Path

_SLUG_RE = re.compile(r"^[a-z0-9_]+$")


def validar_slug(valor: str, campo: str = "slug", max_length: int = 100) -> str:
    """Valida que un slug de proyecto/arco/capítulo sea seguro para filesystem.

    Solo permite minúsculas, dígitos y guiones bajos. Rechaza '..', '/' y otros
    caracteres que puedan usarse para path traversal.
    """
    if not valor:
        raise ValueError(f"{campo} no puede estar vacío")
    if len(valor) > max_length:
        raise ValueError(f"{campo} excede {max_length} caracteres")
    if not _SLUG_RE.match(valor):
        raise ValueError(
            f"{campo}='{valor}' contiene caracteres no permitidos. "
            "Usa solo minúsculas, dígitos y guiones bajos."
        )
    return valor


def validar_ruta_dentro_de_base(ruta: Path, base: Path, campo: str = "ruta") -> Path:
    """Resuelve `ruta` y verifica que quede dentro de `base`."""
    ruta_resuelta = (base / ruta).resolve()
    base_resuelta = base.resolve()
    if base_resuelta not in ruta_resuelta.parents and ruta_resuelta != base_resuelta:
        raise ValueError(f"{campo} '{ruta}' sale del directorio base '{base}'")
    return ruta_resuelta


def validar_url_http(url: str, permitir_loopback: bool = False) -> str:
    """Valida que una URL de notificación/webhook sea http/https y no local.

    Lanza ValueError si el esquema no es http/https, falta host o apunta a
    una IP privada/loopback sin permiso explícito.
    """
    if not url:
        raise ValueError("URL vacía")

    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        raise ValueError(f"URL '{url}' debe usar esquema http o https")
    if not parsed.hostname:
        raise ValueError(f"URL '{url}' no tiene host")

    hostname = parsed.hostname.lower()
    if hostname in {"localhost", "127.0.0.1", "::1"} and not permitir_loopback:
        raise ValueError(
            f"URL '{url}' apunta a loopback; habilita permitir_loopback si es intencional"
        )

    return url
