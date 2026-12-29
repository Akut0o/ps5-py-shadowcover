"""Shareable metadata/cover packs (titles + artwork only)."""
from __future__ import annotations

import json
import zipfile
from io import BytesIO

from .paths import IMAGE_NAMES, valid_title_id

PACK_META = "shadowcover-pack.json"
MAX_PACK_BYTES = 256 * 1024 * 1024


class PackError(Exception):
    pass


def build_pack(entries: list[dict]) -> bytes:
    """entries: [{title_id, titles, default_language, files: {name: bytes}}]"""
    buf = BytesIO()
    manifest = {"format": "shadowcover-pack", "version": 1, "games": []}
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for entry in entries:
            tid = entry["title_id"]
            if not valid_title_id(tid):
                raise PackError(f"Invalid title ID {tid}")
            game = {
                "title_id": tid,
                "default_language": entry.get("default_language") or "en-US",
                "titles": entry.get("titles") or {},
                "files": [],
            }
            for name, data in (entry.get("files") or {}).items():
                if name not in IMAGE_NAMES or not data:
                    continue
                z.writestr(f"{tid}/{name}", data)
                game["files"].append(name)
            manifest["games"].append(game)
        z.writestr(PACK_META, json.dumps(manifest, ensure_ascii=False, indent=2))
    return buf.getvalue()


def read_pack(data: bytes) -> dict:
    if len(data) > MAX_PACK_BYTES:
        raise PackError("Pack is too large")
    try:
        zf = zipfile.ZipFile(BytesIO(data))
    except zipfile.BadZipFile as e:
        raise PackError("Not a ZIP pack") from e
    with zf as z:
        names = z.namelist()
        if PACK_META not in names:
            raise PackError("Pack is missing shadowcover-pack.json")
        try:
            manifest = json.loads(z.read(PACK_META).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as e:
            raise PackError("Pack manifest is invalid") from e
        if manifest.get("format") != "shadowcover-pack":
            raise PackError("Not a ShadowCover pack")
        games = []
        total = 0
        for game in manifest.get("games") or []:
            tid = game.get("title_id")
            if not valid_title_id(tid):
                continue
            files = {}
            for name in game.get("files") or []:
                if name not in IMAGE_NAMES:
                    continue
                path = f"{tid}/{name}"
                if path not in names:
                    continue
                info = z.getinfo(path)
                if info.file_size > 40 * 1024 * 1024:
                    raise PackError(f"{path} is too large")
                total += info.file_size
                if total > MAX_PACK_BYTES:
                    raise PackError("Pack is too large")
                files[name] = z.read(path)
            games.append({
                "title_id": tid,
                "default_language": game.get("default_language") or "en-US",
                "titles": game.get("titles") or {},
                "files": files,
            })
        return {"games": games}
