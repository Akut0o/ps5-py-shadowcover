"""Optional SteamGridDB lookup. Uses the user's own API key. No game downloads."""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request

API = "https://www.steamgriddb.com/api/v2"
MAX_DOWNLOAD = 20 * 1024 * 1024


class SteamGridError(Exception):
    pass


def _get(path: str, key: str) -> dict:
    req = urllib.request.Request(
        API + path,
        headers={"Authorization": f"Bearer {key}", "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise SteamGridError(f"SteamGridDB returned HTTP {e.code}") from e
    except urllib.error.URLError as e:
        raise SteamGridError(f"SteamGridDB is not reachable: {e.reason}") from e


def search(term: str, key: str) -> list[dict]:
    if not key:
        raise SteamGridError("SteamGridDB API key is not set")
    term = (term or "").strip()
    if not term:
        raise SteamGridError("Search term is empty")
    data = _get("/search/autocomplete/" + urllib.parse.quote(term), key)
    items = data.get("data") if isinstance(data, dict) else None
    if not isinstance(items, list):
        return []
    out = []
    for item in items[:20]:
        if isinstance(item, dict) and item.get("id"):
            out.append({"id": item["id"], "name": item.get("name") or str(item["id"])})
    return out


def artwork(game_id: int, key: str) -> dict:
    if not key:
        raise SteamGridError("SteamGridDB API key is not set")
    grids = _get(f"/grids/game/{int(game_id)}", key).get("data") or []
    heroes = _get(f"/heroes/game/{int(game_id)}", key).get("data") or []
    icons = _get(f"/icons/game/{int(game_id)}", key).get("data") or []

    def slim(items, limit=12):
        out = []
        for it in items[:limit]:
            if isinstance(it, dict) and it.get("url"):
                out.append({
                    "url": it["url"],
                    "thumb": it.get("thumb") or it["url"],
                    "width": it.get("width"),
                    "height": it.get("height"),
                })
        return out

    return {"grids": slim(grids), "heroes": slim(heroes), "icons": slim(icons)}


def download(url: str) -> bytes:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise SteamGridError("Only http(s) image URLs are allowed")
    host = parsed.hostname or ""
    if host in ("localhost", "127.0.0.1", "::1") or host.endswith(".local"):
        raise SteamGridError("Refusing to download from a local address")
    req = urllib.request.Request(url, headers={"User-Agent": "ShadowCover/0.3"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            data = r.read(MAX_DOWNLOAD + 1)
    except Exception as e:
        raise SteamGridError(f"Download failed: {e}") from e
    if len(data) > MAX_DOWNLOAD:
        raise SteamGridError("Remote image is too large")
    return data
