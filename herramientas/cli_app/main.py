"""Entry point del CLI terminal de MORGENSTERN."""

from __future__ import annotations

import asyncio

from herramientas.cli_app.app import MorgenCLI


def main() -> int:
    """Punto de entrada síncrono para el CLI interactivo."""
    try:
        return asyncio.run(MorgenCLI().run())
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
