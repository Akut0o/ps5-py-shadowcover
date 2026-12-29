"""Saved connection profiles and optional API keys. Stored next to backups."""
from __future__ import annotations

import json
from pathlib import Path

DEFAULTS = {
    "profiles": [],
    "active_profile": "",
    "steamgriddb_key": "",
    "theme": "dark",
}


class Config:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.data = dict(DEFAULTS)
        self.load()

    def load(self) -> None:
        if not self.path.is_file():
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        if isinstance(raw, dict):
            self.data.update({k: raw[k] for k in DEFAULTS if k in raw})

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(self.path)

    def public(self) -> dict:
        """Config for the UI. The API key is masked."""
        key = self.data.get("steamgriddb_key") or ""
        return {
            "profiles": self.data.get("profiles") or [],
            "active_profile": self.data.get("active_profile") or "",
            "theme": self.data.get("theme") or "dark",
            "steamgriddb_key_set": bool(key),
        }

    def upsert_profile(self, profile: dict) -> dict:
        name = (profile.get("name") or "").strip()
        host = (profile.get("host") or "").strip()
        if not name or not host:
            raise ValueError("Profile needs a name and host")
        item = {
            "name": name,
            "host": host,
            "ftp_port": int(profile.get("ftp_port") or 2121),
            "api_port": int(profile.get("api_port") or 10101),
        }
        profiles = [p for p in self.data.get("profiles") or [] if p.get("name") != name]
        profiles.append(item)
        self.data["profiles"] = profiles
        self.data["active_profile"] = name
        self.save()
        return item

    def delete_profile(self, name: str) -> None:
        self.data["profiles"] = [p for p in self.data.get("profiles") or [] if p.get("name") != name]
        if self.data.get("active_profile") == name:
            self.data["active_profile"] = ""
        self.save()
