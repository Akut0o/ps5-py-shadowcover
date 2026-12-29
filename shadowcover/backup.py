"""Original snapshots and write history. Nothing is written to the console without this."""
from __future__ import annotations

import json
import shutil
import time
import zipfile
from io import BytesIO
from pathlib import Path

from .paths import BACKUP_NAMES, valid_title_id


class BackupError(Exception):
    pass


class BackupStore:
    def __init__(self, root: Path):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def game_dir(self, title_id: str) -> Path:
        if not valid_title_id(title_id):
            raise BackupError("Invalid title ID")
        return self.root / title_id

    def original_path(self, title_id: str, remote: str) -> Path:
        return self.game_dir(title_id) / "original" / remote.lstrip("/")

    def _legacy_path(self, title_id: str, remote: str) -> Path:
        # v0.1 / v0.2 stored files directly under backup/<tid>/<remote>
        return self.game_dir(title_id) / remote.lstrip("/")

    def has_original(self, title_id: str, remote: str) -> bool:
        return self.original_path(title_id, remote).is_file() or self._legacy_original(title_id, remote) is not None

    def _legacy_original(self, title_id: str, remote: str) -> Path | None:
        legacy = self._legacy_path(title_id, remote)
        if legacy.is_file() and "original" not in legacy.parts and "history" not in legacy.parts:
            return legacy
        # v0.1 used title__user__... flattened names in some builds
        flat = self.game_dir(title_id) / remote.lstrip("/").replace("/", "__")
        if flat.is_file():
            return flat
        return None

    def read_original(self, title_id: str, remote: str) -> bytes | None:
        path = self.original_path(title_id, remote)
        if path.is_file():
            return path.read_bytes()
        legacy = self._legacy_original(title_id, remote)
        return legacy.read_bytes() if legacy else None

    def save_original_once(self, title_id: str, remote: str, data: bytes) -> bool:
        """Keep the first-seen original. Returns True if a new original was stored."""
        if self.has_original(title_id, remote):
            return False
        dest = self.original_path(title_id, remote)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        return True

    def record_absent_original(self, title_id: str, remote: str) -> None:
        marker = self.original_path(title_id, remote).with_suffix(
            self.original_path(title_id, remote).suffix + ".absent"
        )
        if not self.has_original(title_id, remote) and not marker.exists():
            marker.parent.mkdir(parents=True, exist_ok=True)
            marker.write_text("absent\n", encoding="utf-8")

    def new_history_id(self) -> str:
        return time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()) + f"-{int(time.time() * 1000) % 1000:03d}"

    def history_dir(self, title_id: str, snap_id: str) -> Path:
        if not snap_id or "/" in snap_id or ".." in snap_id or "\\" in snap_id:
            raise BackupError("Invalid snapshot id")
        return self.game_dir(title_id) / "history" / snap_id

    def snapshot_current(self, title_id: str, files: dict[str, bytes | None], reason: str) -> str:
        """Save the current console bytes (or absence) before a write. Must succeed."""
        snap_id = self.new_history_id()
        dest = self.history_dir(title_id, snap_id)
        dest.mkdir(parents=True, exist_ok=False)
        meta = {"id": snap_id, "reason": reason, "files": {}}
        try:
            for remote, data in files.items():
                rel = remote.lstrip("/")
                meta["files"][remote] = "present" if data is not None else "absent"
                if data is None:
                    continue
                path = dest / rel
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            (dest / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
        except Exception as e:
            shutil.rmtree(dest, ignore_errors=True)
            raise BackupError(f"Could not write backup history: {e}") from e
        return snap_id

    def list_history(self, title_id: str) -> list[dict]:
        base = self.game_dir(title_id) / "history"
        if not base.is_dir():
            return []
        items = []
        for p in sorted(base.iterdir(), reverse=True):
            meta_path = p / "meta.json"
            if not p.is_dir() or not meta_path.is_file():
                continue
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                meta = {"id": p.name, "reason": "unknown", "files": {}}
            items.append(meta)
        return items

    def read_history_file(self, title_id: str, snap_id: str, remote: str) -> bytes | None | object:
        dest = self.history_dir(title_id, snap_id)
        meta_path = dest / "meta.json"
        if not meta_path.is_file():
            raise BackupError("Snapshot not found")
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        state = (meta.get("files") or {}).get(remote)
        if state == "absent":
            return None
        path = dest / remote.lstrip("/")
        if path.is_file():
            return path.read_bytes()
        if state is None:
            raise BackupError(f"Snapshot has no entry for {remote}")
        return None

    def originals_for(self, title_id: str) -> dict[str, bytes]:
        found = {}
        # New layout
        base = self.game_dir(title_id) / "original"
        if base.is_dir():
            for p in base.rglob("*"):
                if p.is_file() and not p.name.endswith(".absent"):
                    remote = "/" + p.relative_to(base).as_posix()
                    found[remote] = p.read_bytes()
        # Legacy layout
        gdir = self.game_dir(title_id)
        if gdir.is_dir():
            for p in gdir.rglob("*"):
                if not p.is_file():
                    continue
                rel = p.relative_to(gdir).as_posix()
                if rel.startswith("original/") or rel.startswith("history/") or rel == "meta.json":
                    continue
                if p.name.endswith(".absent"):
                    continue
                remote = "/" + rel.replace("__", "/")
                found.setdefault(remote, p.read_bytes())
        return found

    def games_with_backups(self) -> list[str]:
        ids = []
        if not self.root.is_dir():
            return ids
        for p in sorted(self.root.iterdir()):
            if p.is_dir() and valid_title_id(p.name):
                ids.append(p.name)
        return ids

    def export_zip(self) -> bytes:
        buf = BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for p in self.root.rglob("*"):
                if p.is_file():
                    z.write(p, p.relative_to(self.root).as_posix())
        return buf.getvalue()

    def import_zip(self, data: bytes, max_files: int = 4000, max_bytes: int = 512 * 1024 * 1024) -> dict:
        added = skipped = 0
        total = 0
        with zipfile.ZipFile(BytesIO(data)) as z:
            infos = z.infolist()
            if len(infos) > max_files:
                raise BackupError("Backup ZIP has too many files")
            for info in infos:
                if info.is_dir():
                    continue
                name = info.filename.replace("\\", "/")
                parts = [p for p in name.split("/") if p]
                if not parts or any(p in (".", "..") for p in parts) or name.startswith("/"):
                    skipped += 1
                    continue
                tid = parts[0]
                if not valid_title_id(tid):
                    skipped += 1
                    continue
                leaf = parts[-1]
                if leaf != "meta.json" and not leaf.endswith(".absent") and leaf not in BACKUP_NAMES:
                    skipped += 1
                    continue
                if info.file_size > 40 * 1024 * 1024:
                    skipped += 1
                    continue
                total += info.file_size
                if total > max_bytes:
                    raise BackupError("Backup ZIP is too large")
                dest = self.root.joinpath(*parts)
                if dest.exists():
                    skipped += 1
                    continue
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(z.read(info))
                added += 1
        return {"added": added, "skipped": skipped}
