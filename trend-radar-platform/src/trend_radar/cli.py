from __future__ import annotations

import argparse

import uvicorn


def main() -> None:
    parser = argparse.ArgumentParser(prog="trend-radar")
    subparsers = parser.add_subparsers(dest="command", required=True)
    serve = subparsers.add_parser("serve", help="run the dashboard and API")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8080)
    serve.add_argument("--reload", action="store_true")
    arguments = parser.parse_args()
    if arguments.command == "serve":
        uvicorn.run(
            "trend_radar.api:app",
            host=arguments.host,
            port=arguments.port,
            reload=arguments.reload,
        )
