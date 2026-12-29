"""Path and title-id checks used before any console access."""
from __future__ import annotations

import re

# ShadowMountPlus title IDs: four letters + five digits. NPXS system apps are excluded.
TITLE_ID_RE = re.compile(r"^(?!NPXS)[A-Z]{4}[0-9]{5}$")
# Homebrew and older dumps sometimes use a slightly wider id; still no path characters.
SAFE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,31}$")

IMAGE_STEMS = ("icon0", "pic0", "pic1")
IMAGE_NAMES = tuple(f"{stem}.{ext}" for stem in IMAGE_STEMS for ext in ("png", "dds"))
BACKUP_NAMES = IMAGE_NAMES + ("param.json",)

# Official PS5 artwork sizes used by this tool (verified against sce_sys layout).
IMAGE_SIZES = {
    "icon0": (512, 512),
    "pic0": (3840, 2160),
    "pic1": (3840, 2160),
}

MAX_IMAGE_BYTES = {
    "icon0": 8 * 1024 * 1024,
    "pic0": 32 * 1024 * 1024,
    "pic1": 32 * 1024 * 1024,
}


def valid_title_id(tid: str) -> bool:
    return bool(tid and (TITLE_ID_RE.fullmatch(tid) or SAFE_ID_RE.fullmatch(tid)))


def normalize_remote(path: str) -> str:
    """Return an absolute POSIX path, or raise ValueError."""
    if not isinstance(path, str) or not path or "\\" in path or "\x00" in path:
        raise ValueError("Invalid remote path")
    if not path.startswith("/"):
        path = "/" + path
    parts = []
    for part in path.split("/"):
        if part in ("", "."):
            continue
        if part == ".." or part.startswith(".."):
            raise ValueError("Path traversal is not allowed")
        parts.append(part)
    if not parts:
        raise ValueError("Invalid remote path")
    return "/" + "/".join(parts)


def is_managed_file(path: str, title_id: str) -> bool:
    """True if this tool is allowed to read or write the remote file."""
    try:
        path = normalize_remote(path)
    except ValueError:
        return False
    name = path.rsplit("/", 1)[-1]
    if name not in BACKUP_NAMES:
        return False
    appmeta = f"/user/appmeta/{title_id}/{name}"
    if path == appmeta:
        return True
    # Folder installs: <game>/sce_sys/<file>
    return path.endswith(f"/sce_sys/{name}") and path.count("/") >= 3


def appmeta_dir(title_id: str) -> str:
    if not valid_title_id(title_id):
        raise ValueError("Invalid title ID")
    return f"/user/appmeta/{title_id}"


def folder_sce_sys(game_path: str) -> str:
    base = normalize_remote(game_path.rstrip("/"))
    return base + "/sce_sys"
