"""Trabajos CPU/FFmpeg en Rust; Python conserva la orquestación editorial.

El binario se descubre en ``bin/`` o con ``MORGENSTERN_NATIVE_BIN``. Sin él,
los pipelines mantienen su implementación Python. Un fallo nativo se propaga.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

from herramientas import config


def native_binary() -> Path | None:
    """Resuelve el ejecutable nativo del sistema, sin descargar ni compilar al arrancar."""
    explicit = os.getenv("MORGENSTERN_NATIVE_BIN", "").strip()
    if explicit:
        path = Path(explicit)
        if not path.is_file():
            raise FileNotFoundError(f"MORGENSTERN_NATIVE_BIN no existe: {path}")
        return path
    suffix = ".exe" if sys.platform == "win32" else ""
    path = config.ROOT_DIR / "bin" / f"morgenstern-native{suffix}"
    return path if path.is_file() else None


def execute_native(request: dict[str, Any], *, timeout: float = 960) -> dict[str, Any]:
    """Ejecuta un trabajo nativo explícito y devuelve su resultado JSON."""
    executable = native_binary()
    if executable is None:
        raise FileNotFoundError("No está instalado morgenstern-native")
    result = subprocess.run(
        [str(executable)],
        input=json.dumps(request, ensure_ascii=False),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=timeout,
        check=False,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0,
    )
    if result.returncode != 0:
        raise RuntimeError(f"El motor nativo terminó con {result.returncode}: {result.stderr}")
    try:
        response = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError("Respuesta inválida del motor nativo") from exc
    if not isinstance(response, dict) or response.get("ok") is not True:
        raise RuntimeError(
            str(response.get("error", "Trabajo nativo rechazado"))
            if isinstance(response, dict)
            else "Contrato nativo inválido"
        )
    data = response.get("data")
    if not isinstance(data, dict):
        raise RuntimeError("El resultado nativo debe ser un objeto")
    return data


async def execute_native_async(request: dict[str, Any], *, timeout: float = 960) -> dict[str, Any]:
    """Ejecuta el trabajo sin bloquear el event loop de los agentes."""
    return await asyncio.to_thread(execute_native, request, timeout=timeout)


def media_limits() -> dict[str, int]:
    """Límites compartidos de CPU y tiempo de los trabajos multimedia."""
    threads = int(os.getenv("MORGENSTERN_MEDIA_THREADS", "2"))
    seconds = int(os.getenv("MORGENSTERN_MEDIA_TIMEOUT_SECONDS", "900"))
    if not 1 <= threads <= 16 or not 1 <= seconds <= 86400:
        raise ValueError("Usa 1–16 threads y 1–86400 segundos para multimedia")
    return {"threads": threads, "timeout_seconds": seconds}


def main() -> None:
    """CLI mínimo: ejecuta una petición JSON contenida en un archivo local."""
    parser = argparse.ArgumentParser(description="Trabajos nativos de MORGENSTERN")
    parser.add_argument("request", type=Path)
    args = parser.parse_args()
    print(json.dumps(execute_native(json.loads(args.request.read_text(encoding="utf-8")))))


if __name__ == "__main__":
    main()
