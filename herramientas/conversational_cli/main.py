"""Entry point del CLI conversacional de MORGENSTERN."""

from __future__ import annotations

import argparse
import contextlib
import logging
import sys

from herramientas.conversational_cli.app import MorgenTextualApp
from herramientas.services.telemetry import configurar_logging_json


def main(argv: list[str] | None = None) -> int:
    """Punto de entrada síncrono del CLI conversacional."""
    parser = argparse.ArgumentParser(
        prog="morgenstern",
        description="MORGENSTERN Conversational CLI",
    )
    parser.add_argument("--provider", default=None, help="LLM provider")
    parser.add_argument("--model", default=None, help="LLM model")
    parser.add_argument("--json-log", action="store_true", help="Enable JSON logs")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    if args.json_log:
        with contextlib.suppress(Exception):
            configurar_logging_json()

    app = MorgenTextualApp(llm_provider=args.provider, llm_model=args.model)
    try:
        app.run()
    except KeyboardInterrupt:
        print("\nInterrupted by user.")
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
