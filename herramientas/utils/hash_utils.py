"""Utilidades de hashing para caché incremental y detección de cambios."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
from typing import Any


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


def hash_archivos(rutas: list[Path]) -> dict[Path, str]:
    """Calcula hashes independientes por lote; Rust usa concurrencia acotada.

    Los hashes conservan exactamente el contrato SHA-256 del contenido binario.
    """
    from herramientas.utils.native_runtime import execute_native, native_binary

    if not rutas:
        return {}
    # En archivos pequeños, el arranque del proceso cuesta más que el propio hash.
    if native_binary() and (
        len(rutas) >= 4 or sum(path.stat().st_size for path in rutas) >= 1_048_576
    ):
        result = execute_native(
            {
                "operation": "hash_files",
                "paths": [str(p.resolve()) for p in rutas],
                "concurrency": int(os.getenv("MORGENSTERN_HASH_CONCURRENCY", "2")),
            },
            timeout=120,
        )
        files = result["files"]
        if not isinstance(files, list) or len(files) != len(rutas):
            raise RuntimeError("El motor nativo devolvió un lote incompleto")
        return {path: str(item["sha256"]) for path, item in zip(rutas, files, strict=True)}
    return {path: hash_archivo(path) for path in rutas}


class SourceHasher:
    """Construye hashes SHA-256 agregando múltiples fuentes de cambio.

    Permite incluir en la huella de caché el contenido de archivos, cadenas,
    diccionarios de configuración y versiones de librerías, de modo que un
    cambio en cualquiera de ellos invalide la caché incremental.
    """

    def __init__(self) -> None:
        self._sha = hashlib.sha256()

    def update_text(self, text: str) -> SourceHasher:
        """Incorpora una cadena de texto al hash."""
        self._sha.update(text.encode("utf-8"))
        return self

    def update_file(self, ruta: Path | None) -> SourceHasher:
        """Incorpora el contenido binario de un archivo si existe."""
        if ruta and ruta.exists():
            with ruta.open("rb") as f:
                for bloque in iter(lambda: f.read(8192), b""):
                    self._sha.update(bloque)
        return self

    def update_dict(self, data: dict[str, Any]) -> SourceHasher:
        """Incorpora un diccionario serializado de forma estable."""
        self._sha.update(json.dumps(data, sort_keys=True, ensure_ascii=False).encode("utf-8"))
        return self

    @staticmethod
    def _version_modulo(nombre: str) -> str | None:
        try:
            mod = __import__(nombre)
        except ImportError:
            return None
        return getattr(mod, "__version__", None)

    def update_module_version(self, nombre: str) -> SourceHasher:
        """Incorpora la versión de un módulo si está disponible."""
        version = self._version_modulo(nombre)
        if version is not None:
            self.update_text(f"{nombre}=={version}")
        return self

    def hexdigest(self) -> str:
        """Devuelve el hash SHA-256 resultante."""
        return self._sha.hexdigest()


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
