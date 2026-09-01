"""Guardarraíl de versión única de MORGENSTERN.

Garantiza que ``pyproject.toml`` y ``herramientas/__init__.py`` nunca diverjan
y que ningún módulo de ``herramientas/`` hardcodee una versión ``1x.y.z``
distinta de ``__version__``.
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

from herramientas import __version__

ROOT = Path(__file__).resolve().parents[1]
PATRON_VERSION = re.compile(r"\b1\d\.\d+\.\d+\b")


def _version_pyproject() -> str:
    """Resuelve la versión efectiva declarada en pyproject.toml."""
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    proyecto = data["project"]
    if "version" in proyecto.get("dynamic", []):
        attr = data["tool"]["setuptools"]["dynamic"]["version"]["attr"]
        modulo, _, nombre = attr.rpartition(".")
        namespace: dict[str, object] = {}
        init = ROOT / modulo.replace(".", "/") / "__init__.py"
        exec(init.read_text(encoding="utf-8"), namespace)  # noqa: S102
        return str(namespace[nombre])
    return str(proyecto["version"])


def test_pyproject_coincide_con_init() -> None:
    """pyproject.toml y herramientas/__init__.py deben declarar la misma versión."""
    assert _version_pyproject() == __version__


def test_sin_versiones_hardcodeadas_en_herramientas() -> None:
    """Ningún módulo puede hardcodear una versión 1x.y.z distinta de __version__."""
    ofensores: list[str] = []
    for ruta in sorted((ROOT / "herramientas").rglob("*.py")):
        if ruta.name == "__init__.py" and ruta.parent.name == "herramientas":
            continue  # fuente única de verdad
        for n_linea, linea in enumerate(
            ruta.read_text(encoding="utf-8").splitlines(), start=1
        ):
            for coincidencia in PATRON_VERSION.findall(linea):
                if coincidencia != __version__:
                    ofensores.append(f"{ruta.relative_to(ROOT)}:{n_linea} → {coincidencia}")
    assert not ofensores, "Versiones hardcodeadas distintas de __version__:\n" + "\n".join(
        ofensores
    )
