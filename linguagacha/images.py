from __future__ import annotations

from pathlib import Path

_EXTENSION_BY_DETECTED = {
    "png": {".png"},
    "jpg": {".jpg", ".jpeg"},
    "webp": {".webp"},
    "bmp": {".bmp"},
    "gif": {".gif"},
    "avif": {".avif"},
}


def sniff_image_extension(data: bytes) -> str | None:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    if data.startswith(b"BM"):
        return "bmp"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if len(data) >= 12 and data[4:8] == b"ftyp" and data[8:12] in (b"avif", b"avis"):
        return "avif"
    return None


def build_upload_filename(index: int, filename: str, data: bytes) -> str:
    detected = sniff_image_extension(data)
    if detected is None:
        raise ValueError("Unsupported image content")
    source = Path(filename)
    if source.name and source.suffix.lower() in _EXTENSION_BY_DETECTED[detected]:
        return source.name
    return f"image-{index}.{detected}"
