"""CLI launcher for SubForge backend (used by dev scripts and PyInstaller sidecar)."""

from __future__ import annotations

import argparse
import os

import uvicorn

from app.main import app


def main() -> None:
    parser = argparse.ArgumentParser(description="Run SubForge FastAPI backend")
    parser.add_argument("--host", default=os.environ.get("SUBFORGE_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("SUBFORGE_PORT", "8765")))
    parser.add_argument("--reload", action="store_true")
    args = parser.parse_args()

    if args.reload:
        uvicorn.run("app.main:app", host=args.host, port=args.port, reload=True)
    else:
        uvicorn.run(app, host=args.host, port=args.port, log_level="info")


if __name__ == "__main__":
    main()
