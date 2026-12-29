"""Local mock of a PS5 file tree plus a tiny ShadowMountPlus API."""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .console import LocalConsole
from .paramjson import encode_param

SAMPLE_GAMES = [
    {
        "title_id": "PPSA01234",
        "title_name": "Sample Quest",
        "path": "/data/games/PPSA01234",
        "source_type": "folder",
        "platform": "ps5",
        "titles": {"en-US": "Sample Quest", "de-DE": "Beispielquest", "ja-JP": "サンプルクエスト"},
    },
    {
        "title_id": "CUSA05678",
        "title_name": "Ridge Racer Demo",
        "path": "/mnt/usb0/images/CUSA05678.ffpkg",
        "source_type": "image",
        "platform": "ps4",
        "titles": {"en-US": "Ridge Racer Demo", "de-DE": "Ridge Racer Demo"},
    },
    {
        "title_id": "PPSA09999",
        "title_name": "Night Drive",
        "path": "/data/games/PPSA09999",
        "source_type": "folder",
        "platform": "ps5",
        "titles": {"en-US": "Night Drive", "ja-JP": "ナイトドライブ"},
    },
]


def _png(width: int, height: int, color: tuple[int, int, int]) -> bytes:
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (width, height), color)
    draw = ImageDraw.Draw(img)
    draw.rectangle((8, 8, width - 9, height - 9), outline=(255, 255, 255), width=max(2, width // 64))
    buf = BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def _param(game: dict) -> bytes:
    loc = {"defaultLanguage": "en-US"}
    for lang, title in game["titles"].items():
        loc[lang] = {"titleName": title}
    data = {
        "titleId": game["title_id"],
        "contentId": f"UP0000-{game['title_id']}_00-SHADOWCOVERDEMO0",
        "contentVersion": "01.000.000",
        "masterVersion": "01.00",
        "applicationCategoryType": 0,
        "localizedParameters": loc,
    }
    return encode_param(data)


def ensure_tree(root: Path) -> Path:
    root = Path(root)
    con = LocalConsole(root)
    colors = {
        "PPSA01234": ((40, 90, 180), (20, 30, 60)),
        "CUSA05678": ((180, 70, 40), (50, 20, 16)),
        "PPSA09999": ((30, 120, 90), (10, 30, 24)),
    }
    for game in SAMPLE_GAMES:
        icon_c, bg_c = colors[game["title_id"]]
        files = {
            "param.json": _param(game),
            "icon0.png": _png(512, 512, icon_c),
            "pic0.png": _png(3840, 2160, bg_c),
            "pic1.png": _png(3840, 2160, bg_c),
        }
        for name, data in files.items():
            dest = f"/user/appmeta/{game['title_id']}/{name}"
            if con.read(dest) is None:
                con.write(dest, data)
        if game["source_type"] == "folder":
            for name, data in files.items():
                dest = f"{game['path']}/sce_sys/{name}"
                if con.read(dest) is None:
                    con.write(dest, data)
    return root


def _game_record(game: dict) -> dict:
    return {
        "path": game["path"],
        "runtime_path": game["path"] if game["source_type"] == "folder" else "",
        "backport_path": "",
        "source_type": game["source_type"],
        "image_type": "" if game["source_type"] == "folder" else "pfs",
        "platform": game["platform"],
        "title_id": game["title_id"],
        "content_id": f"UP0000-{game['title_id']}_00-SHADOWCOVERDEMO0",
        "title_name": game["title_name"],
        "version": "01.000.000",
        "last_access_time": "",
        "install_time": "",
        "icon_url": f"/api/v1/games/icon?title_id={game['title_id']}&size=thumb",
        "app_db_size_bytes": 0,
        "installed": True,
        "managed": True,
        "mounted": True,
        "image_backed": game["source_type"] == "image",
        "source_available": True,
        "installed_pkg": False,
        "can_uninstall": False,
        "can_manage_source": False,
        "can_toggle_fakelib": False,
        "ignore_global_fakelib": False,
        "fakelib_mode": "",
        "fakelib_mode_override": "",
        "fakelib_default_mode": "",
        "fakelib_enabled": False,
        "fakelib_effective_enabled": False,
    }


class MockApi:
    def __init__(self, root: Path, host: str = "127.0.0.1", port: int = 0):
        self.root = Path(root)
        self.console = LocalConsole(self.root)
        handler = self._handler()
        self.httpd = ThreadingHTTPServer((host, port), handler)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    def _handler(self):
        mock = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, body: bytes, ctype="application/json", code=200):
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                parsed = urlparse(self.path)
                if parsed.path == "/api/v1/games/icon":
                    qs = parse_qs(parsed.query)
                    tid = (qs.get("title_id") or [""])[0]
                    data = mock.console.read(f"/user/appmeta/{tid}/icon0.png")
                    if not data:
                        return self._send(b'{"error":"missing"}', code=404)
                    return self._send(data, "image/png")
                self._send(b'{"error":"not found"}', code=404)

            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                if length:
                    self.rfile.read(length)
                if self.path == "/api/v1/version":
                    body = {
                        "status": 0,
                        "api_version": 1,
                        "shadowmount_version": "mock-1.7",
                        "capabilities": ["list_games", "game_icon", "rescan"],
                    }
                    return self._send(json.dumps(body).encode())
                if self.path == "/api/v1/games":
                    games = []
                    for sample in SAMPLE_GAMES:
                        rec = _game_record(sample)
                        raw = mock.console.read(f"/user/appmeta/{sample['title_id']}/param.json")
                        if raw:
                            try:
                                data = json.loads(raw.decode("utf-8-sig"))
                                loc = data.get("localizedParameters") or {}
                                lang = loc.get("defaultLanguage") or "en-US"
                                title = (loc.get(lang) or {}).get("titleName")
                                if title:
                                    rec["title_name"] = title
                            except Exception:
                                pass
                        games.append(rec)
                    return self._send(json.dumps({"games": games}).encode())
                if self.path == "/api/v1/scan":
                    return self._send(json.dumps({
                        "status": 0, "queued": True, "reset_attempts": False,
                        "scan_queued": True, "scan_deferred": False, "scan_deferred_reason": "",
                    }).encode())
                self._send(b'{"error":"not found"}', code=404)

        return H

    def start(self) -> "MockApi":
        self.thread.start()
        return self

    def stop(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
