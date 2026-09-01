"""Portapapeles multiplataforma para la TUI conversacional."""

from __future__ import annotations

import logging
import subprocess

logger = logging.getLogger(__name__)


def copy_to_clipboard(text: str) -> bool:
    """Copia ``text`` al portapapeles del sistema.

    Soporta Windows, macOS y sistemas con ``xclip``/``xsel``/``wl-copy``.
    """
    if not text:
        return False
    try:
        import sys

        if sys.platform == "win32":
            # El texto viaja por stdin para evitar problemas de quoting al
            # interpolar comillas simples/dobles en el comando de PowerShell.
            subprocess.run(
                [
                    "powershell",
                    "-NoProfile",
                    "-NonInteractive",
                    "-command",
                    "[Console]::In.ReadToEnd() | Set-Clipboard",
                ],
                input=text,
                check=True,
                capture_output=True,
                text=True,
            )
        elif sys.platform == "darwin":
            subprocess.run(["pbcopy"], input=text, check=True, text=True)
        else:
            for cmd in (
                ["xclip", "-selection", "clipboard"],
                ["xsel", "--clipboard", "--input"],
                ["wl-copy"],
            ):
                try:
                    subprocess.run(cmd, input=text, check=True, text=True)
                    break
                except (subprocess.CalledProcessError, FileNotFoundError):
                    continue
            else:
                return False
        return True
    except Exception as exc:  # pragma: no cover - OS differences
        logger.warning("No se pudo copiar al portapapeles: %s", exc)
        return False
