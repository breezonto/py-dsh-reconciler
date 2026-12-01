"""Command-line entry point for running the reconciliation service."""

from __future__ import annotations

import argparse
import os


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="drecon",
        description="Run the extensible reconciliation service.",
    )
    parser.add_argument(
        "--config",
        default=None,
        help="Path to the JSON configuration file (default: $DRECON_CONFIG or config.json).",
    )
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1).")
    parser.add_argument("--port", type=int, default=8000, help="Bind port (default: 8000).")
    parser.add_argument("--reload", action="store_true", help="Enable auto-reload for development.")
    args = parser.parse_args()

    if args.config:
        os.environ["DRECON_CONFIG"] = args.config

    import uvicorn

    if args.reload:
        uvicorn.run(
            "drecon.app:create_app",
            factory=True,
            host=args.host,
            port=args.port,
            reload=True,
        )
    else:
        from .app import create_app
        from .config import load_settings

        uvicorn.run(create_app(load_settings(args.config)), host=args.host, port=args.port)


if __name__ == "__main__":
    main()
