"""High-level operations: list, preview, apply, restore, batch."""
from __future__ import annotations

import base64
import csv
import io
import threading
from pathlib import Path

from .api import ApiError, ShadowMount, probe_api
from .backup import BackupError, BackupStore
from .console import Console, ConsoleError, FtpConsole, LocalConsole, probe_ftp
from .images import ImageError, prepare_slot, to_dds
from .packs import PackError, build_pack, read_pack
from .paramjson import (
    apply_edits,
    decode_param,
    default_language,
    encode_param,
    field_list,
    language_titles,
    title_for,
    unified_diff,
    validate,
)
from .paths import (
    IMAGE_NAMES,
    IMAGE_SIZES,
    appmeta_dir,
    folder_sce_sys,
    is_managed_file,
    valid_title_id,
)

WRITE_LOCK = threading.Lock()


class EngineError(Exception):
    pass


class Engine:
    def __init__(
        self,
        backup: BackupStore,
        host: str = "",
        ftp_port: int = 2121,
        api_port: int = 10101,
        mock_root: Path | None = None,
        texconv: Path | None = None,
    ):
        self.backup = backup
        self.host = host
        self.ftp_port = ftp_port
        self.api_port = api_port
        self.mock_root = Path(mock_root) if mock_root else None
        self.texconv = texconv
        self._games_cache: list[dict] = []

    def connect_to(self, host: str, ftp_port: int = 2121, api_port: int = 10101) -> None:
        self.host = host
        self.ftp_port = int(ftp_port)
        self.api_port = int(api_port)
        self.mock_root = None
        self._games_cache = []

    def api(self) -> ShadowMount:
        if self.mock_root:
            return ShadowMount("127.0.0.1", self.api_port)
        if not self.host:
            raise EngineError("Not connected to a PS5")
        return ShadowMount(self.host, self.api_port)

    def console(self) -> Console:
        if self.mock_root:
            return LocalConsole(self.mock_root)
        if not self.host:
            raise EngineError("Not connected to a PS5")
        return FtpConsole(self.host, self.ftp_port)

    def status(self) -> dict:
        if self.mock_root:
            api = probe_api("127.0.0.1", self.api_port)
            return {
                "connected": True,
                "mock": True,
                "host": "mock",
                "ftp": {"ok": True, "banner": "mock filesystem", "error": ""},
                "api": api,
                "firmware_hint": (
                    "Mock console. On a real PS5 this tool cannot read the firmware version; "
                    "it needs ShadowMountPlus (LAN API) and an FTP payload. Jailbreaks including "
                    "firmware 14.xx use this same layout when those services are running."
                ),
                "refresh_hint": self._refresh_hint(api),
            }
        if not self.host:
            return {
                "connected": False,
                "mock": False,
                "host": "",
                "ftp": {"ok": False, "banner": "", "error": "not connected"},
                "api": {"ok": False, "error": "not connected", "capabilities": []},
                "firmware_hint": "Enter the PS5 LAN address, or scan the local network.",
                "refresh_hint": "",
            }
        api = probe_api(self.host, self.api_port)
        ftp = probe_ftp(self.host, self.ftp_port)
        hint = (
            "This tool cannot read the PS5 firmware version from ShadowMountPlus. "
            "If the API and FTP are reachable, editing works the same way on current "
            "jailbreaks, including firmware 14.xx. A missing service is a payload problem, "
            "not a title-art problem."
        )
        warnings = []
        if not api.get("ok"):
            warnings.append("ShadowMountPlus API is not reachable. Enable LAN access on the payload (port 10101).")
        if not ftp.get("ok"):
            warnings.append("FTP is not reachable. Start the FTP payload (default port 2121), for example from etaHEN.")
        return {
            "connected": bool(api.get("ok") and ftp.get("ok")),
            "mock": False,
            "host": self.host,
            "ftp_port": self.ftp_port,
            "api_port": self.api_port,
            "ftp": ftp,
            "api": api,
            "warnings": warnings,
            "firmware_hint": hint,
            "refresh_hint": self._refresh_hint(api),
        }

    def _refresh_hint(self, api: dict) -> str:
        caps = api.get("capabilities") or []
        if "rescan" in caps:
            return (
                "After writing, ShadowMountPlus can rescan so its library picks up the new files. "
                "The PS5 home screen often still needs the game closed, and sometimes a reboot, "
                "before the new name or art appears. This tool does not reboot the console."
            )
        return (
            "After writing, close the game if it is running. If the home screen still shows the "
            "old name or art, reboot the PS5. ShadowMountPlus on this console did not advertise "
            "a rescan capability."
        )

    def games(self) -> list[dict]:
        games = self.api().games()
        self._games_cache = games
        return games

    def game(self, title_id: str) -> dict:
        if not valid_title_id(title_id):
            raise EngineError("Invalid title ID")
        games = self._games_cache or self.games()
        for g in games:
            if g.get("title_id") == title_id:
                return g
        games = self.games()
        for g in games:
            if g.get("title_id") == title_id:
                return g
        raise EngineError(f"Game {title_id} was not found")

    def target_dirs(self, game: dict) -> list[str]:
        tid = game["title_id"]
        dirs = [appmeta_dir(tid)]
        if game.get("source_type") == "folder" and game.get("path"):
            try:
                dirs.append(folder_sce_sys(game["path"]))
            except ValueError as e:
                raise EngineError(f"Unsafe game path from API: {e}") from e
        return dirs

    def managed_paths(self, game: dict) -> list[str]:
        paths = []
        for folder in self.target_dirs(game):
            for name in IMAGE_NAMES + ("param.json",):
                paths.append(f"{folder}/{name}")
        return paths

    def load_param(self, title_id: str) -> dict:
        game = self.game(title_id)
        path = f"{appmeta_dir(title_id)}/param.json"
        with self.console() as con:
            raw = con.read(path)
            if raw is None and game.get("source_type") == "folder":
                raw = con.read(folder_sce_sys(game["path"]) + "/param.json")
        if raw is None:
            raise EngineError("param.json was not found")
        data = decode_param(raw)
        return {
            "raw": raw.decode("utf-8-sig"),
            "data": data,
            "fields": field_list(data),
            "titles": language_titles(data),
            "default_language": default_language(data),
            "title": title_for(data),
            "validation": validate(data, title_id),
        }

    def preview(self, payload: dict) -> dict:
        title_id = payload["id"]
        current = self.load_param(title_id)
        new = apply_edits(current["data"], payload)
        return {
            "diff": unified_diff(current["data"], new),
            "validation": validate(new, title_id),
            "title": title_for(new),
            "titles": language_titles(new),
            "default_language": default_language(new),
            "unchanged": current["data"] == new,
        }

    def _decode_images(self, images: dict) -> dict:
        prepared = {}
        for key, value in (images or {}).items():
            if key not in IMAGE_NAMES:
                raise EngineError(f"Unexpected image name {key}")
            raw = base64.b64decode(value) if isinstance(value, str) else value
            slot = key.split(".")[0]
            keep_dds = key.endswith(".dds")
            prepared[key] = prepare_slot(slot, raw, keep_dds=keep_dds)
        return prepared

    def _collect_current(self, con: Console, paths: list[str]) -> dict[str, bytes | None]:
        current = {}
        for path in paths:
            current[path] = con.read(path)
        return current

    def _backup_before_write(self, title_id: str, current: dict[str, bytes | None], reason: str) -> str:
        try:
            for path, data in current.items():
                if data is not None:
                    self.backup.save_original_once(title_id, path, data)
                else:
                    self.backup.record_absent_original(title_id, path)
            return self.backup.snapshot_current(title_id, current, reason)
        except (OSError, BackupError) as e:
            raise EngineError(f"Backup failed, console was not changed: {e}") from e

    def apply(self, payload: dict) -> dict:
        if not payload.get("confirm"):
            raise EngineError("Save was not confirmed")
        title_id = payload["id"]
        game = self.game(title_id)
        dirs = self.target_dirs(game)
        images = self._decode_images(payload.get("images") or {})
        edits = {
            "name_all": payload.get("name_all") or payload.get("name") or "",
            "titles": payload.get("titles") or {},
            "default_language": payload.get("default_language"),
            "changes": payload.get("changes") or [],
        }
        wants_param = bool(edits["name_all"] or edits["titles"] or edits["default_language"] or edits["changes"])
        log = []
        with WRITE_LOCK:
            with self.console() as con:
                paths = self.managed_paths(game)
                current = self._collect_current(con, paths)
                planned: dict[str, bytes] = {}
                param_preview = None
                if wants_param:
                    for folder in dirs:
                        raw = current.get(f"{folder}/param.json")
                        if raw is None:
                            log.append(f"No param.json in {folder}")
                            continue
                        try:
                            data = decode_param(raw)
                            new = apply_edits(data, edits)
                            report = validate(new, title_id)
                            if not report["ok"]:
                                raise EngineError("param.json validation failed: " + "; ".join(report["errors"]))
                            planned[f"{folder}/param.json"] = encode_param(new)
                            param_preview = report
                            for w in report["warnings"]:
                                log.append("Warning: " + w)
                        except (ValueError, EngineError) as e:
                            raise EngineError(f"{folder}/param.json: {e}") from e
                for folder in dirs:
                    for key, item in images.items():
                        slot = key.split(".")[0]
                        png_path = f"{folder}/{slot}.png"
                        dds_path = f"{folder}/{slot}.dds"
                        if item["kind"] == "dds" and item.get("dds") and key.endswith(".dds"):
                            planned[dds_path] = item["dds"]
                            if item.get("png"):
                                planned[png_path] = item["png"]
                            continue
                        png = item["png"]
                        planned[png_path] = png
                        old_dds = current.get(dds_path)
                        if old_dds:
                            try:
                                planned[dds_path] = to_dds(png, old_dds, self.texconv)
                            except (ImageError, Exception) as e:
                                log.append(f"Error: {dds_path}: {e}")
                if not planned:
                    return {"msg": "Nothing to change.", "log": log, "snapshot": None}
                # Only snapshot files we are about to overwrite, plus their siblings already collected.
                snap_files = {p: current.get(p) for p in planned}
                snap = self._backup_before_write(title_id, snap_files, "save")
                for path, data in planned.items():
                    if not is_managed_file(path, title_id):
                        raise EngineError(f"Refusing to write {path}")
                    try:
                        con.write(path, data)
                        log.append(f"OK: {path}")
                    except ConsoleError as e:
                        log.append(f"Error: {e}")
        hint = self.status().get("refresh_hint") or ""
        return {
            "msg": "\n".join(log) or "Nothing to change.",
            "log": log,
            "snapshot": snap,
            "refresh_hint": hint,
            "validation": param_preview,
        }

    def restore_original(self, title_id: str, confirm: bool) -> dict:
        if not confirm:
            raise EngineError("Restore was not confirmed")
        if not valid_title_id(title_id):
            raise EngineError("Invalid title ID")
        originals = self.backup.originals_for(title_id)
        if not originals:
            raise EngineError("No original backup for this game")
        return self._write_snapshot_files(title_id, originals, "restore-original")

    def restore_history(self, title_id: str, snap_id: str, confirm: bool) -> dict:
        if not confirm:
            raise EngineError("Restore was not confirmed")
        history = self.backup.list_history(title_id)
        meta = next((h for h in history if h.get("id") == snap_id), None)
        if not meta:
            raise EngineError("Snapshot not found")
        files = {}
        absent = []
        for remote, state in (meta.get("files") or {}).items():
            data = self.backup.read_history_file(title_id, snap_id, remote)
            if data is None:
                absent.append(remote)
            else:
                files[remote] = data
        result = self._write_snapshot_files(title_id, files, f"restore-{snap_id}")
        if absent:
            result["msg"] += "\nLeft unchanged (absent in that snapshot): " + ", ".join(absent)
        return result

    def restore_all(self, confirm: bool) -> dict:
        if not confirm:
            raise EngineError("Restore was not confirmed")
        logs = []
        for tid in self.backup.games_with_backups():
            try:
                r = self.restore_original(tid, True)
                logs.append(f"{tid}: {r['msg']}")
            except Exception as e:
                logs.append(f"{tid}: {e}")
        return {"msg": "\n".join(logs) or "No backups found."}

    def _write_snapshot_files(self, title_id: str, files: dict[str, bytes], reason: str) -> dict:
        log = []
        with WRITE_LOCK:
            with self.console() as con:
                current = {}
                for path in files:
                    if not is_managed_file(path, title_id) and not path.startswith(f"/user/appmeta/{title_id}/"):
                        # Legacy backups may still be valid managed files; re-check after normalize.
                        if not is_managed_file(path, title_id):
                            raise EngineError(f"Refusing to restore unexpected path {path}")
                    current[path] = con.read(path)
                snap = self._backup_before_write(title_id, current, reason)
                for path, data in files.items():
                    if not is_managed_file(path, title_id):
                        raise EngineError(f"Refusing to restore unexpected path {path}")
                    try:
                        con.write(path, data)
                        log.append(f"OK: {path}")
                    except ConsoleError as e:
                        log.append(f"Error: {e}")
        return {"msg": f"{len(log)} file(s) restored.\n" + "\n".join(log), "snapshot": snap, "log": log}

    def backup_all(self) -> dict:
        new = kept = 0
        errors = []
        with self.console() as con:
            for g in self.games():
                tid = g["title_id"]
                if not valid_title_id(tid):
                    continue
                try:
                    paths = self.managed_paths(g)
                except EngineError as e:
                    errors.append(str(e))
                    continue
                for path in paths:
                    if self.backup.has_original(tid, path):
                        kept += 1
                        continue
                    try:
                        data = con.read(path)
                        if data is not None:
                            self.backup.save_original_once(tid, path, data)
                            new += 1
                    except ConsoleError as e:
                        errors.append(f"{path}: {e}")
        msg = f"{new} file(s) backed up, {kept} already saved, {len(errors)} error(s)."
        if errors:
            msg += "\n" + "\n".join(errors)
        return {"msg": msg, "new": new, "kept": kept, "errors": errors}

    def history(self, title_id: str) -> dict:
        return {
            "original": bool(self.backup.originals_for(title_id)),
            "history": self.backup.list_history(title_id),
        }

    def export_csv(self) -> str:
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["title_id", "title_name", "default_language", "source_type", "platform"])
        for g in self.games():
            w.writerow([
                g.get("title_id", ""),
                g.get("name") or g.get("title_name") or "",
                "",
                g.get("source_type", ""),
                g.get("platform", ""),
            ])
        return buf.getvalue()

    def import_csv(self, text: str) -> list[dict]:
        rows = []
        reader = csv.DictReader(io.StringIO(text))
        if not reader.fieldnames or "title_id" not in reader.fieldnames:
            raise EngineError("CSV needs a title_id column")
        for row in reader:
            tid = (row.get("title_id") or "").strip()
            if not valid_title_id(tid):
                continue
            rows.append({
                "title_id": tid,
                "title_name": (row.get("title_name") or row.get("name") or "").strip(),
                "icon": (row.get("icon") or "").strip(),
                "pic0": (row.get("pic0") or "").strip(),
                "pic1": (row.get("pic1") or "").strip(),
            })
        return rows

    def batch_rename(self, items: list[dict], confirm: bool) -> dict:
        if not confirm:
            raise EngineError("Batch save was not confirmed")
        logs = []
        for item in items:
            tid = item.get("title_id") or item.get("id")
            name = (item.get("title_name") or item.get("name") or "").strip()
            images = item.get("images") or {}
            if not name and not images:
                continue
            try:
                r = self.apply({
                    "id": tid,
                    "name_all": name,
                    "images": images,
                    "confirm": True,
                })
                logs.append(f"{tid}: {r['msg']}")
            except Exception as e:
                logs.append(f"{tid}: {e}")
        return {"msg": "\n".join(logs) or "Nothing to change."}

    def export_pack(self, title_ids: list[str] | None = None) -> bytes:
        entries = []
        games = self.games()
        wanted = set(title_ids) if title_ids else {g["title_id"] for g in games}
        with self.console() as con:
            for g in games:
                tid = g["title_id"]
                if tid not in wanted:
                    continue
                try:
                    param = self.load_param(tid)
                    titles = param["titles"]
                    default = param["default_language"]
                except Exception:
                    titles, default = {}, "en-US"
                files = {}
                folder = appmeta_dir(tid)
                for name in IMAGE_NAMES:
                    data = con.read(f"{folder}/{name}")
                    if data:
                        files[name] = data
                entries.append({
                    "title_id": tid,
                    "titles": titles,
                    "default_language": default,
                    "files": files,
                })
        return build_pack(entries)

    def import_pack(self, data: bytes, confirm: bool) -> dict:
        if not confirm:
            raise EngineError("Pack import was not confirmed")
        pack = read_pack(data)
        logs = []
        for game in pack["games"]:
            images = {name: base64.b64encode(raw).decode("ascii") for name, raw in game["files"].items()}
            titles = game.get("titles") or {}
            try:
                r = self.apply({
                    "id": game["title_id"],
                    "titles": titles,
                    "default_language": game.get("default_language"),
                    "images": images,
                    "confirm": True,
                })
                logs.append(f"{game['title_id']}: {r['msg']}")
            except Exception as e:
                logs.append(f"{game['title_id']}: {e}")
        return {"msg": "\n".join(logs) or "Pack contained no matching games."}

    def rescan(self) -> dict:
        try:
            result = self.api().rescan()
        except ApiError as e:
            raise EngineError(str(e)) from e
        return {"msg": "ShadowMountPlus rescan requested.", "result": result}

    def current_art(self, title_id: str, slot: str) -> bytes | None:
        if slot not in IMAGE_SIZES:
            raise EngineError("Unknown image slot")
        folder = appmeta_dir(title_id)
        with self.console() as con:
            png = con.read(f"{folder}/{slot}.png")
            if png:
                return png
            dds = con.read(f"{folder}/{slot}.dds")
        if dds:
            from .images import dds_to_png
            return dds_to_png(dds)
        return None
