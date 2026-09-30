"""Preferencias de la aplicación basadas en entorno y persistencia dotenv atómica."""

from __future__ import annotations

import argparse
import os
import shutil
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from dotenv import set_key
from filelock import FileLock

SETTING_KEYS = {
    "LLM_PROVIDER",
    "LLM_MODEL",
    "LLM_LOCAL_FALLBACK_ENABLED",
    "LLM_FALLBACK_PROVIDER",
    "MORGENSTERN_THEME",
}


def save_settings(path: Path, values: dict[str, str]) -> None:
    """Actualiza solo preferencias conocidas, preservando secretos y comentarios existentes."""
    if not values.keys() <= SETTING_KEYS:
        raise ValueError("Configuración no permitida.")
    if path.is_symlink():
        raise ValueError("No se puede modificar un .env enlazado.")
    with FileLock(str(path) + ".lock", timeout=10):
        descriptor, filename = tempfile.mkstemp(prefix=".settings-", dir=path.parent)
        temporary = Path(filename)
        os.close(descriptor)
        try:
            if path.exists():
                shutil.copy2(path, temporary)
            for key, value in values.items():
                set_key(str(temporary), key, value)
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


@contextmanager
def settings_environment(values: dict[str, str]) -> Iterator[None]:
    """Aplica preferencias en memoria y revierte el entorno si la operación falla."""
    if not values.keys() <= SETTING_KEYS:
        raise ValueError("Configuración no permitida.")
    previous = {key: os.environ.get(key) for key in values}
    os.environ.update(values)
    try:
        yield
    except BaseException:
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        raise


def main() -> None:
    """Muestra únicamente los nombres de las preferencias editables, nunca secretos."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    print("\n".join(sorted(SETTING_KEYS)))


if __name__ == "__main__":
    main()
