"""Command-line entry point."""
from __future__ import annotations

import argparse
import sys
import webbrowser
from pathlib import Path

from . import __version__
from .backup import BackupStore
from .config import Config
from .engine import Engine
from .mock_ps5 import MockApi, ensure_tree
from .server import App, serve


def data_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="shadowcover",
        description="Edit PS5 game names, artwork and param.json from your browser.",
    )
    p.add_argument("host", nargs="?", help="PS5 LAN address")
    p.add_argument("ftp_port", nargs="?", type=int, default=2121, help="FTP port (default 2121)")
    p.add_argument("--api-port", type=int, default=10101, help="ShadowMountPlus API port")
    p.add_argument("--port", type=int, default=8765, help="Local web UI port")
    p.add_argument("--bind", default="127.0.0.1", help="Local bind address (default 127.0.0.1)")
    p.add_argument("--mock", metavar="DIR", help="Use a local mock PS5 tree instead of a console")
    p.add_argument("--no-browser", action="store_true", help="Do not open a browser")
    p.add_argument("--version", action="version", version=f"ShadowCover {__version__}")
    return p


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    root = data_dir()
    backup = BackupStore(root / "backup")
    config = Config(root / "shadowcover-config.json")
    mock_api = None
    mock_root = None
    host = args.host or ""
    api_port = args.api_port

    if args.mock:
        mock_root = ensure_tree(Path(args.mock))
        mock_api = MockApi(mock_root).start()
        api_port = mock_api.port
        host = "127.0.0.1"
        print(f"Mock PS5 tree: {mock_root}")
        print(f"Mock ShadowMountPlus API: http://127.0.0.1:{api_port}")

    texconv = root / "texconv.exe"
    engine = Engine(
        backup=backup,
        host=host,
        ftp_port=args.ftp_port,
        api_port=api_port,
        mock_root=mock_root,
        texconv=texconv if texconv.exists() else None,
    )
    app = App(engine, config, args.bind, args.port)
    httpd = serve(app)
    url = f"http://127.0.0.1:{args.port}" if args.bind in ("0.0.0.0", "::") else f"http://{args.bind}:{args.port}"
    print(f"ShadowCover {__version__}")
    print(f"Web UI: {url}")
    if args.bind not in ("127.0.0.1", "localhost", "::1"):
        print("Warning: the UI is not bound to localhost. Use this only on a trusted machine.")
    if not args.no_browser:
        webbrowser.open(url)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        httpd.server_close()
        if mock_api:
            mock_api.stop()


if __name__ == "__main__":
    main()
