"""Validate, crop and convert PS5 artwork."""
from __future__ import annotations

import io
import shutil
import struct
import subprocess
import tempfile
from pathlib import Path

from .paths import IMAGE_SIZES, MAX_IMAGE_BYTES

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
JPEG_MAGIC = b"\xff\xd8\xff"
DDS_MAGIC = b"DDS "


class ImageError(ValueError):
    pass


def sniff(data: bytes) -> str:
    if data.startswith(PNG_MAGIC):
        return "png"
    if data.startswith(JPEG_MAGIC):
        return "jpeg"
    if data.startswith(DDS_MAGIC):
        return "dds"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    return "unknown"


def inspect_raster(data: bytes) -> dict:
    from PIL import Image
    kind = sniff(data)
    if kind == "dds":
        return inspect_dds(data)
    if kind == "unknown":
        raise ImageError("Unsupported image format (use PNG, JPEG, WebP or DDS)")
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except Exception as e:
        raise ImageError(f"Could not read image: {e}") from e
    return {
        "format": kind,
        "width": img.width,
        "height": img.height,
        "mode": img.mode,
        "bytes": len(data),
    }


def inspect_dds(data: bytes) -> dict:
    if len(data) < 128 or data[:4] != DDS_MAGIC:
        raise ImageError("Not a DDS file")
    height, width = struct.unpack_from("<II", data, 12)
    mips = max(1, struct.unpack_from("<I", data, 28)[0])
    fourcc = data[84:88]
    dxgi = struct.unpack_from("<I", data, 128)[0] if fourcc == b"DX10" and len(data) >= 132 else None
    return {
        "format": "dds",
        "width": width,
        "height": height,
        "mips": mips,
        "fourcc": fourcc.decode("latin1").strip("\x00"),
        "dxgi": dxgi,
        "bytes": len(data),
    }


def cover_crop_png(data: bytes, width: int, height: int) -> bytes:
    from PIL import Image
    try:
        img = Image.open(io.BytesIO(data))
        img = img.convert("RGBA")
    except Exception as e:
        raise ImageError(f"Could not read image: {e}") from e
    src_w, src_h = img.size
    if src_w < 1 or src_h < 1:
        raise ImageError("Image has no pixels")
    scale = max(width / src_w, height / src_h)
    new_w, new_h = max(1, round(src_w * scale)), max(1, round(src_h * scale))
    img = img.resize((new_w, new_h), Image.LANCZOS)
    left = max(0, (new_w - width) // 2)
    top = max(0, (new_h - height) // 2)
    img = img.crop((left, top, left + width, top + height))
    if img.size != (width, height):
        canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        canvas.paste(img, (0, 0))
        img = canvas
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def prepare_slot(slot: str, data: bytes, keep_dds: bool = False) -> dict:
    """Validate and convert an upload for icon0/pic0/pic1. Returns png bytes and notes."""
    if slot not in IMAGE_SIZES:
        raise ImageError("Unknown image slot")
    width, height = IMAGE_SIZES[slot]
    notes = []
    kind = sniff(data)
    if kind == "dds":
        info = inspect_dds(data)
        if keep_dds:
            if (info["width"], info["height"]) != (width, height):
                notes.append(f"DDS is {info['width']}×{info['height']}, expected {width}×{height}")
            return {"kind": "dds", "dds": data, "png": dds_to_png(data), "info": info, "notes": notes}
        png = dds_to_png(data)
        if png is None:
            raise ImageError("Could not decode DDS; upload a PNG or a readable DDS")
        data = png
        kind = "png"
        notes.append("DDS was decoded and will be rebuilt to match the original console format")
    info = inspect_raster(data)
    if info["bytes"] > MAX_IMAGE_BYTES[slot] * 2:
        raise ImageError(f"Image is too large ({info['bytes']} bytes)")
    if (info["width"], info["height"]) != (width, height):
        notes.append(f"Resized from {info['width']}×{info['height']} to {width}×{height}")
    png = cover_crop_png(data, width, height)
    if len(png) > MAX_IMAGE_BYTES[slot]:
        notes.append(f"PNG is {len(png)} bytes; large files can fail to display")
    return {
        "kind": "png",
        "png": png,
        "dds": None,
        "info": {"format": "png", "width": width, "height": height, "bytes": len(png)},
        "notes": notes,
        "source": info,
    }


def dds_to_png(data: bytes) -> bytes | None:
    from PIL import Image
    try:
        img = Image.open(io.BytesIO(data))
        buf = io.BytesIO()
        img.convert("RGBA").save(buf, "PNG")
        return buf.getvalue()
    except Exception:
        return None


def to_dds(png: bytes, old: bytes, texconv: Path | None = None) -> bytes:
    """Creates a DDS with the size, format and mipmap count of the original."""
    from PIL import Image
    if len(old) < 128 or old[:4] != DDS_MAGIC:
        raise ImageError("Original file is not a DDS")
    height, width = struct.unpack_from("<II", old, 12)
    mips = max(1, struct.unpack_from("<I", old, 28)[0])
    fourcc = old[84:88]
    img = Image.open(io.BytesIO(png)).convert("RGBA").resize((width, height), Image.LANCZOS)
    if fourcc in (b"DXT1", b"DXT5"):
        parts = []
        for i in range(mips):
            buf = io.BytesIO()
            img.resize((max(1, width >> i), max(1, height >> i)), Image.LANCZOS).save(
                buf, "DDS", pixel_format=fourcc.decode()
            )
            parts.append(buf.getvalue())
        head = bytearray(parts[0][:128])
        if mips > 1:
            head[8:12] = struct.pack("<I", struct.unpack_from("<I", head, 8)[0] | 0x20000)
            head[28:32] = struct.pack("<I", mips)
            head[108:112] = struct.pack("<I", 0x401008)
        return bytes(head) + b"".join(x[128:] for x in parts)
    dxgi = struct.unpack_from("<I", old, 128)[0] if fourcc == b"DX10" and len(old) >= 148 else None
    fmt = {98: "BC7_UNORM", 99: "BC7_UNORM_SRGB"}.get(dxgi)
    if not fmt:
        raise ImageError(f"Unsupported DDS format ({fourcc!r}, DXGI {dxgi})")
    exe = None
    if texconv and Path(texconv).exists():
        exe = str(texconv)
    else:
        exe = shutil.which("texconv") or shutil.which("texconv.exe")
    if not exe or not Path(exe).exists():
        raise ImageError("BC7 conversion needs texconv (DirectXTex) next to the tool or on PATH")
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "in.png"
        img.save(src)
        subprocess.run(
            [exe, "-f", fmt, "-m", str(mips), "-dx10", "-y", "-o", tmp, str(src)],
            check=True, capture_output=True,
        )
        return (Path(tmp) / "in.dds").read_bytes()
