"""Local web UI. Binds to localhost unless the user asks otherwise."""
from __future__ import annotations

import base64
import json
import mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import __version__
from .config import Config
from .discovery import scan_lan
from .engine import Engine, EngineError
from .images import ImageError, prepare_slot
from .paths import valid_title_id
from .steamgrid import SteamGridError, artwork, download, search

def _web_dir() -> Path:
    if getattr(__import__("sys"), "frozen", False):
        return Path(__import__("sys")._MEIPASS) / "shadowcover" / "web"
    return Path(__file__).resolve().parent / "web"


WEB = _web_dir()
MAX_BODY = 64 * 1024 * 1024


def allowed_hosts(bind: str, port: int) -> set[str]:
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}", f"[::1]:{port}"}
    if bind not in ("127.0.0.1", "localhost", "::1"):
        hosts.add(f"{bind}:{port}")
    return hosts


class App:
    def __init__(self, engine: Engine, config: Config, bind: str, port: int):
        self.engine = engine
        self.config = config
        self.bind = bind
        self.port = port
        self.hosts = allowed_hosts(bind, port)


def make_handler(app: App):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _host_ok(self) -> bool:
            host = (self.headers.get("Host") or "").lower()
            return host in {h.lower() for h in app.hosts} or (
                app.bind in ("0.0.0.0", "::") and host.endswith(f":{app.port}")
            )

        def send_body(self, body, ctype="application/json", code=200, download=None):
            if not isinstance(body, (bytes, bytearray)):
                body = json.dumps(body, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "no-store")
            if download:
                self.send_header("Content-Disposition", f'attachment; filename="{download}"')
            self.end_headers()
            self.wfile.write(body)

        def send_error_json(self, message, code=400):
            self.send_body({"error": str(message)}, code=code)

        def do_GET(self):
            if not self._host_ok():
                return self.send_error(403)
            try:
                self.route_get()
            except Exception as e:
                self.send_error_json(e, 500)

        def do_POST(self):
            if not self._host_ok() or self.headers.get("X-Editor") != "1":
                return self.send_error(403)
            try:
                length = int(self.headers.get("Content-Length") or 0)
                if length > MAX_BODY:
                    return self.send_error_json("Request is too large", 413)
                raw = self.rfile.read(length) if length else b"{}"
                try:
                    data = json.loads(raw.decode("utf-8") or "{}")
                except (UnicodeDecodeError, json.JSONDecodeError):
                    return self.send_error_json("Invalid JSON")
                if not isinstance(data, dict):
                    return self.send_error_json("JSON object required")
                self.route_post(data)
            except EngineError as e:
                self.send_error_json(e, 400)
            except Exception as e:
                self.send_error_json(e, 500)

        def route_get(self):
            parsed = urlparse(self.path)
            path = parsed.path
            qs = parse_qs(parsed.query)
            eng = app.engine
            if path == "/favicon.ico":
                return self.send_body(b"", "image/x-icon", code=204)
            if path == "/":
                return self._file(WEB / "index.html", "text/html; charset=utf-8")
            if path in ("/app.css", "/app.js"):
                return self._file(WEB / path.lstrip("/"))
            if path == "/status":
                return self.send_body(eng.status())
            if path == "/config":
                pub = app.config.public()
                pub["version"] = __version__
                pub["connected_host"] = "" if eng.mock_root else eng.host
                pub["mock"] = bool(eng.mock_root)
                return self.send_body(pub)
            if path == "/games":
                return self.send_body(eng.games())
            if path == "/param":
                tid = (qs.get("id") or [""])[0]
                if not valid_title_id(tid):
                    return self.send_error_json("Invalid title ID")
                info = eng.load_param(tid)
                info.pop("data", None)
                return self.send_body(info)
            if path == "/history":
                tid = (qs.get("id") or [""])[0]
                if not valid_title_id(tid):
                    return self.send_error_json("Invalid title ID")
                return self.send_body(eng.history(tid))
            if path == "/icon":
                tid = (qs.get("id") or [""])[0]
                if not valid_title_id(tid):
                    return self.send_error_json("Invalid title ID")
                try:
                    raw, ctype = eng.api().icon(tid, "cover")
                    return self.send_body(raw, ctype)
                except Exception:
                    art = eng.current_art(tid, "icon0")
                    if art:
                        return self.send_body(art, "image/png")
                    return self.send_error(404)
            if path == "/art":
                tid = (qs.get("id") or [""])[0]
                slot = (qs.get("slot") or [""])[0]
                if not valid_title_id(tid):
                    return self.send_error_json("Invalid title ID")
                art = eng.current_art(tid, slot)
                if not art:
                    return self.send_error(404)
                return self.send_body(art, "image/png")
            if path == "/export-backup":
                return self.send_body(eng.backup.export_zip(), "application/zip", download="shadowcover-backup.zip")
            if path == "/export-csv":
                return self.send_body(eng.export_csv().encode("utf-8"), "text/csv; charset=utf-8", download="shadowcover-games.csv")
            if path == "/export-pack":
                return self.send_body(eng.export_pack(), "application/zip", download="shadowcover-pack.zip")
            self.send_error(404)

        def route_post(self, data: dict):
            eng = app.engine
            path = urlparse(self.path).path
            if path == "/connect":
                host = (data.get("host") or "").strip()
                if not host or any(c in host for c in "/\\ "):
                    raise EngineError("Invalid host")
                eng.connect_to(host, int(data.get("ftp_port") or 2121), int(data.get("api_port") or 10101))
                return self.send_body(eng.status())
            if path == "/discover":
                return self.send_body({"hosts": scan_lan()})
            if path == "/profiles":
                return self.send_body(app.config.upsert_profile(data))
            if path == "/profiles/delete":
                app.config.delete_profile(data.get("name") or "")
                return self.send_body({"ok": True})
            if path == "/config/key":
                app.config.data["steamgriddb_key"] = (data.get("steamgriddb_key") or "").strip()
                app.config.save()
                return self.send_body({"ok": True, "steamgriddb_key_set": bool(app.config.data["steamgriddb_key"])})
            if path == "/prepare-image":
                slot = data.get("slot")
                raw = base64.b64decode(data.get("data") or "")
                try:
                    prep = prepare_slot(slot, raw, keep_dds=bool(data.get("keep_dds")))
                except ImageError as e:
                    raise EngineError(str(e)) from e
                preview = prep.get("png")
                return self.send_body({
                    "info": prep.get("info"),
                    "notes": prep.get("notes") or [],
                    "preview": base64.b64encode(preview).decode("ascii") if preview else "",
                })
            if path == "/preview":
                self._need_id(data)
                return self.send_body(eng.preview(data))
            if path == "/apply":
                self._need_id(data)
                return self.send_body(eng.apply(data))
            if path == "/restore":
                self._need_id(data)
                return self.send_body(eng.restore_original(data["id"], bool(data.get("confirm"))))
            if path == "/restore-history":
                self._need_id(data)
                return self.send_body(eng.restore_history(data["id"], data.get("snapshot") or "", bool(data.get("confirm"))))
            if path == "/restore-all":
                return self.send_body(eng.restore_all(bool(data.get("confirm"))))
            if path == "/backupall":
                return self.send_body(eng.backup_all())
            if path == "/import-backup":
                raw = base64.b64decode(data.get("zip") or "")
                result = eng.backup.import_zip(raw)
                return self.send_body({"msg": f"{result['added']} file(s) imported, {result['skipped']} skipped."})
            if path == "/import-csv":
                return self.send_body({"rows": eng.import_csv(data.get("csv") or "")})
            if path == "/batch":
                return self.send_body(eng.batch_rename(data.get("items") or [], bool(data.get("confirm"))))
            if path == "/import-pack":
                raw = base64.b64decode(data.get("zip") or "")
                return self.send_body(eng.import_pack(raw, bool(data.get("confirm"))))
            if path == "/rescan":
                return self.send_body(eng.rescan())
            if path == "/sgdb/search":
                key = app.config.data.get("steamgriddb_key") or ""
                try:
                    return self.send_body({"results": search(data.get("q") or "", key)})
                except SteamGridError as e:
                    raise EngineError(str(e)) from e
            if path == "/sgdb/art":
                key = app.config.data.get("steamgriddb_key") or ""
                try:
                    return self.send_body(artwork(int(data.get("id")), key))
                except (SteamGridError, TypeError, ValueError) as e:
                    raise EngineError(str(e)) from e
            if path == "/sgdb/download":
                slot = data.get("slot") or "icon0"
                try:
                    raw = download(data.get("url") or "")
                    prep = prepare_slot(slot, raw)
                except (SteamGridError, ImageError) as e:
                    raise EngineError(str(e)) from e
                return self.send_body({
                    "data": base64.b64encode(prep["png"]).decode("ascii"),
                    "preview": base64.b64encode(prep["png"]).decode("ascii"),
                    "notes": prep.get("notes") or [],
                })
            self.send_error(404)

        def _need_id(self, data):
            if not valid_title_id(data.get("id") or ""):
                raise EngineError("Invalid title ID")

        def _file(self, path: Path, ctype: str | None = None):
            if not path.is_file():
                return self.send_error(404)
            data = path.read_bytes()
            ctype = ctype or mimetypes.guess_type(path.name)[0] or "application/octet-stream"
            self.send_body(data, ctype)

    return H


def serve(app: App) -> ThreadingHTTPServer:
    httpd = ThreadingHTTPServer((app.bind, app.port), make_handler(app))
    return httpd
