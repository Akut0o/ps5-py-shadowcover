"""param.json parsing, editing, validation and diffs."""
from __future__ import annotations

import json
import re
from typing import Any

# Community reports: the home screen name is limited to 127 UTF-8 bytes.
TITLE_NAME_MAX_BYTES = 127
TITLE_NAME_WARN_BYTES = 100

REQUIRED_FIELDS = ("titleId",)
PROTECTED_KEYS = {
    "titleId",
    "title_id",
    "contentId",
    "contentVersion",
    "masterVersion",
    "originContentVersion",
    "targetContentVersion",
    "applicationCategoryType",
    "applicationDrmType",
    "attribute",
    "attribute2",
    "attribute3",
    "sdkVersion",
    "requiredSystemSoftwareVersion",
    "conceptId",
}

LANG_RE = re.compile(r"^[a-z]{2}-[A-Z0-9]{2,3}$")
CONTENT_VERSION_RE = re.compile(r"^\d{2}\.\d{3}\.\d{3}$")
MASTER_VERSION_RE = re.compile(r"^\d{2}\.\d{2}$")
TITLE_ID_RE = re.compile(r"^[A-Z]{4}[0-9]{5}$")


def decode_param(raw: bytes) -> dict:
    if raw is None:
        raise ValueError("param.json is missing")
    if b"\x00" in raw:
        raise ValueError("param.json is not valid UTF-8 text")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as e:
        raise ValueError("param.json is not valid UTF-8") from e
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        raise ValueError(f"param.json is not valid JSON: {e}") from e
    if not isinstance(data, dict):
        raise ValueError("param.json must be a JSON object")
    return data


def encode_param(data: dict) -> bytes:
    return (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def flatten(value: Any, path: tuple = ()):
    if isinstance(value, dict):
        items = value.items()
    elif isinstance(value, list):
        items = enumerate(value)
    else:
        yield list(path), value
        return
    for k, v in items:
        yield from flatten(v, path + (k,))


def field_list(data: dict) -> list[dict]:
    out = []
    for path, value in flatten(data):
        key = ".".join(map(str, path))
        leaf = str(path[-1]) if path else ""
        out.append({
            "path": path,
            "key": key,
            "value": value if isinstance(value, str) else json.dumps(value, ensure_ascii=False),
            "protected": leaf in PROTECTED_KEYS or (path and path[0] in PROTECTED_KEYS),
            "safe": leaf in ("titleName", "defaultLanguage") or key.endswith(".titleName"),
        })
    return out


def localized(data: dict) -> dict:
    loc = data.get("localizedParameters")
    return loc if isinstance(loc, dict) else {}


def default_language(data: dict) -> str:
    loc = localized(data)
    lang = loc.get("defaultLanguage")
    return lang if isinstance(lang, str) and lang else "en-US"


def title_for(data: dict, lang: str | None = None) -> str:
    loc = localized(data)
    lang = lang or default_language(data)
    block = loc.get(lang)
    if isinstance(block, dict) and isinstance(block.get("titleName"), str):
        return block["titleName"]
    if isinstance(data.get("titleName"), str):
        return data["titleName"]
    for key, block in loc.items():
        if key != "defaultLanguage" and isinstance(block, dict) and isinstance(block.get("titleName"), str):
            return block["titleName"]
    return ""


def language_titles(data: dict) -> dict[str, str]:
    loc = localized(data)
    titles = {}
    for key, block in loc.items():
        if key == "defaultLanguage":
            continue
        if isinstance(block, dict) and isinstance(block.get("titleName"), str):
            titles[key] = block["titleName"]
    return titles


def _set_path(data: Any, path: list, value: Any) -> None:
    if not path:
        raise ValueError("Empty field path")
    node = data
    for key in path[:-1]:
        node = node[key]
    node[path[-1]] = value


def _get_path(data: Any, path: list) -> Any:
    node = data
    for key in path:
        node = node[key]
    return node


def apply_edits(data: dict, edits: dict) -> dict:
    """Apply a structured edit. Returns a new dict (deep copy via JSON)."""
    out = json.loads(json.dumps(data))
    name_all = (edits.get("name_all") or "").strip()
    titles = edits.get("titles") or {}
    default_lang = edits.get("default_language")
    changes = edits.get("changes") or []

    if name_all or titles or default_lang:
        loc = out.setdefault("localizedParameters", {})
        if not isinstance(loc, dict):
            raise ValueError("localizedParameters must be an object")
        if default_lang:
            if not isinstance(default_lang, str) or not default_lang.strip():
                raise ValueError("defaultLanguage is empty")
            loc["defaultLanguage"] = default_lang.strip()
        if name_all:
            langs = [k for k, v in loc.items() if k != "defaultLanguage" and isinstance(v, dict)]
            if not langs:
                lang = loc.get("defaultLanguage") if isinstance(loc.get("defaultLanguage"), str) else "en-US"
                loc.setdefault(lang, {})
                langs = [lang]
            for lang in langs:
                loc[lang]["titleName"] = name_all
            if isinstance(out.get("titleName"), str):
                out["titleName"] = name_all
        for lang, title in titles.items():
            if lang == "defaultLanguage":
                continue
            if not isinstance(lang, str) or not isinstance(title, str):
                raise ValueError("Invalid localized title")
            block = loc.setdefault(lang, {})
            if not isinstance(block, dict):
                raise ValueError(f"localizedParameters.{lang} must be an object")
            block["titleName"] = title

    for change in changes:
        path = change.get("path")
        if not isinstance(path, list) or not path:
            raise ValueError("Invalid field path")
        try:
            old = _get_path(out, path)
        except (KeyError, IndexError, TypeError) as e:
            raise ValueError(f"{'.'.join(map(str, path))}: field does not exist") from e
        new = change.get("value")
        if not isinstance(old, str):
            if isinstance(new, str):
                try:
                    new = json.loads(new)
                except json.JSONDecodeError as e:
                    raise ValueError(f"{'.'.join(map(str, path))}: invalid JSON value") from e
            if type(new) is not type(old):
                # JSON numbers: allow int where the file had int.
                raise ValueError(f"{'.'.join(map(str, path))}: wrong data type")
        elif not isinstance(new, str):
            new = str(new)
        _set_path(out, path, new)
    return out


def validate(data: dict, title_id: str | None = None) -> dict:
    errors: list[str] = []
    warnings: list[str] = []

    tid = data.get("titleId") or data.get("title_id")
    if not tid:
        errors.append("Missing titleId")
    elif not isinstance(tid, str):
        errors.append("titleId must be a string")
    elif not TITLE_ID_RE.fullmatch(tid):
        warnings.append(f"titleId {tid!r} is not a normal PPSA/CUSA id")
    if title_id and isinstance(tid, str) and tid != title_id:
        warnings.append(f"titleId {tid} does not match the selected game {title_id}")

    content_id = data.get("contentId")
    if content_id is not None:
        if not isinstance(content_id, str):
            errors.append("contentId must be a string")
        elif title_id and title_id not in content_id:
            warnings.append("contentId does not contain the title ID")

    for field, pattern, label in (
        ("contentVersion", CONTENT_VERSION_RE, "NN.NNN.NNN"),
        ("masterVersion", MASTER_VERSION_RE, "NN.NN"),
    ):
        value = data.get(field)
        if isinstance(value, str) and value and not pattern.fullmatch(value):
            warnings.append(f"{field} {value!r} does not look like {label}")

    loc = data.get("localizedParameters")
    if loc is None:
        if not isinstance(data.get("titleName"), str) or not data.get("titleName"):
            errors.append("Missing localizedParameters / titleName")
    elif not isinstance(loc, dict):
        errors.append("localizedParameters must be an object")
    else:
        default = loc.get("defaultLanguage")
        if not isinstance(default, str) or not default:
            errors.append("localizedParameters.defaultLanguage is missing")
        elif default not in loc or not isinstance(loc.get(default), dict):
            errors.append(f"localizedParameters.{default} is missing (default language needs a title)")
        for lang, block in loc.items():
            if lang == "defaultLanguage":
                continue
            if not isinstance(block, dict):
                errors.append(f"localizedParameters.{lang} must be an object")
                continue
            name = block.get("titleName")
            if not isinstance(name, str) or not name.strip():
                errors.append(f"{lang}: titleName is empty")
                continue
            nbytes = len(name.encode("utf-8"))
            if nbytes > TITLE_NAME_MAX_BYTES:
                errors.append(f"{lang}: titleName is {nbytes} UTF-8 bytes (max {TITLE_NAME_MAX_BYTES})")
            elif nbytes > TITLE_NAME_WARN_BYTES:
                warnings.append(f"{lang}: titleName is {nbytes} UTF-8 bytes and may be truncated")
            if any(ord(ch) < 32 for ch in name):
                errors.append(f"{lang}: titleName contains control characters")

    raw = encode_param(data)
    if len(raw) > 1024 * 1024:
        errors.append("param.json is larger than 1 MiB")

    return {"ok": not errors, "errors": errors, "warnings": warnings}


def unified_diff(old: dict, new: dict) -> str:
    import difflib
    a = encode_param(old).decode("utf-8").splitlines()
    b = encode_param(new).decode("utf-8").splitlines()
    return "\n".join(difflib.unified_diff(a, b, fromfile="param.json (console)", tofile="param.json (new)", lineterm=""))
