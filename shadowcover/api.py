"""ShadowMountPlus HTTP API client."""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any


class ApiError(Exception):
    pass


class ShadowMount:
    def __init__(self, host: str, port: int = 10101, timeout: float = 15):
        self.host = host
        self.port = port
        self.timeout = timeout
        self.base = f"http://{host}:{port}"

    def _request(self, method: str, path: str, body: bytes | None = None, timeout: float | None = None):
        headers = {}
        data = None
        if method == "POST":
            data = body if body is not None else b"{}"
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(self.base + path, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout or self.timeout) as r:
                return r.status, r.headers.get("Content-Type", ""), r.read()
        except urllib.error.HTTPError as e:
            raise ApiError(f"ShadowMountPlus {path} returned HTTP {e.code}") from e
        except urllib.error.URLError as e:
            raise ApiError(f"ShadowMountPlus is not reachable at {self.base}: {e.reason}") from e
        except TimeoutError as e:
            raise ApiError(f"ShadowMountPlus timed out at {self.base}") from e

    def post_json(self, path: str, payload: dict | None = None) -> Any:
        body = json.dumps(payload or {}).encode()
        _, _, raw = self._request("POST", path, body)
        try:
            return json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as e:
            raise ApiError(f"ShadowMountPlus {path} returned invalid JSON") from e

    def version(self) -> dict:
        data = self.post_json("/api/v1/version")
        if not isinstance(data, dict):
            raise ApiError("Unexpected version response")
        return data

    def games(self) -> list[dict]:
        data = self.post_json("/api/v1/games")
        games = data.get("games") if isinstance(data, dict) else None
        if not isinstance(games, list):
            raise ApiError("ShadowMountPlus game list is missing")
        out = []
        for g in games:
            if not isinstance(g, dict) or not g.get("title_id"):
                continue
            item = dict(g)
            # v0.1 UI used "name"; the API field is title_name.
            item["name"] = g.get("title_name") or g.get("name") or g["title_id"]
            out.append(item)
        return out

    def icon(self, title_id: str, size: str = "cover") -> tuple[bytes, str]:
        path = f"/api/v1/games/icon?title_id={title_id}&size={size}"
        _, ctype, raw = self._request("GET", path)
        if not raw:
            raise ApiError("Empty icon")
        return raw, (ctype or "image/png").split(";")[0]

    def rescan(self) -> dict:
        return self.post_json("/api/v1/scan", {})


def probe_api(host: str, port: int = 10101, timeout: float = 3) -> dict:
    client = ShadowMount(host, port, timeout=timeout)
    try:
        ver = client.version()
        return {
            "ok": True,
            "shadowmount_version": ver.get("shadowmount_version") or "",
            "api_version": ver.get("api_version"),
            "capabilities": ver.get("capabilities") or [],
            "error": "",
        }
    except Exception as e:
        # Older payloads may lack /version but still list games.
        try:
            client.games()
            return {
                "ok": True,
                "shadowmount_version": "",
                "api_version": None,
                "capabilities": ["list_games"],
                "error": "",
            }
        except Exception:
            return {
                "ok": False,
                "shadowmount_version": "",
                "api_version": None,
                "capabilities": [],
                "error": str(e),
            }
