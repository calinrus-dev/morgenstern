"""Utilidades de hashing para caché incremental y detección de cambios."""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path


def hash_contenido(texto: str) -> str:
    """Devuelve el hash SHA-256 de un texto en UTF-8."""
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def hash_archivo(ruta: Path) -> str:
    """Devuelve el hash SHA-256 del contenido de un archivo."""
    sha256 = hashlib.sha256()
    with ruta.open("rb") as f:
        for bloque in iter(lambda: f.read(8192), b""):
            sha256.update(bloque)
    return sha256.hexdigest()


def main() -> None:
    """CLI mínimo: calcula SHA-256 de archivos o texto."""
    parser = argparse.ArgumentParser(description="Calcula hashes SHA-256.")
    parser.add_argument("entrada", help="Ruta de archivo o texto a hashear.")
    parser.add_argument(
        "--archivo",
        action="store_true",
        help="Tratar la entrada como ruta de archivo.",
    )
    args = parser.parse_args()

    valor = hash_archivo(Path(args.entrada)) if args.archivo else hash_contenido(args.entrada)
    print(valor)


if __name__ == "__main__":
    main()
