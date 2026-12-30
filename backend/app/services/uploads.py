import hashlib
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException, UploadFile
from PIL import Image

from app.core.config import settings
from app.database.models import Evidence
from app.models.audio import speech
from app.models.video import frames


def sniff(head: bytes) -> tuple[str, str] | None:
    """Return (kind, format) from the file signature; names and MIME types are client-controlled."""
    if head.startswith(b"\xff\xd8\xff"):
        return "image", "jpg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image", "png"
    if head.startswith(b"RIFF"):
        return {b"WEBP": ("image", "webp"), b"WAVE": ("audio", "wav"), b"AVI ": ("video", "avi")}.get(head[8:12])
    if head[4:8] == b"ftyp":
        brand = head[8:12]
        if brand in (b"M4A ", b"M4B "):
            return "audio", "m4a"
        if brand[:3] in (b"hei", b"hev", b"avi", b"mif", b"msf"):  # HEIC/AVIF stills
            return None
        return "video", "mov" if brand == b"qt  " else "mp4"
    if head.startswith(b"\x1aE\xdf\xa3"):
        return "video", "webm"
    if head.startswith(b"fLaC"):
        return "audio", "flac"
    if head.startswith(b"OggS"):
        return "audio", "ogg"
    if head.startswith(b"ID3") or (len(head) > 1 and head[0] == 0xFF and head[1] & 0xE6 == 0xE2):
        return "audio", "mp3"
    return None


def evidence_path(evidence: Evidence) -> Path:
    return settings.storage_dir / "uploads" / evidence.investigation_id / f"{evidence.id}.{evidence.format}"


def check_image(path: Path, name: str):
    """Decode the whole image so damaged files are refused now instead of failing during analysis."""
    try:
        with Image.open(path, formats=["JPEG", "PNG", "WEBP"]) as image:
            too_big = image.width * image.height > settings.max_image_megapixels * 1_000_000
            if not too_big:
                image.load()
    except Image.DecompressionBombError:
        too_big = True
    except Exception as exc:  # Pillow plugins raise many types on malformed data
        raise HTTPException(422, f"{name}: the image is damaged and cannot be read") from exc
    if too_big:
        raise HTTPException(413, f"{name}: images are limited to {settings.max_image_megapixels} megapixels")


def check_playable(path: Path, name: str, kind: str):
    try:
        (frames if kind == "video" else speech).check(path)
    except frames.TooLarge as exc:
        raise HTTPException(413, f"{name}: video frames are limited to {settings.max_video_megapixels} megapixels") from exc
    except Exception as exc:  # decoders raise many types on malformed data
        raise HTTPException(422, f"{name}: the {kind} is damaged or uses an unsupported codec") from exc


def save_upload(file: UploadFile, folder: Path) -> Evidence:
    name = Path((file.filename or "unnamed").replace("\\", "/")).name[-255:]
    detected = sniff(file.file.read(16))
    if not detected:
        raise HTTPException(415, f"{name}: not a supported image, video or audio file")
    kind, fmt = detected
    limit = settings.max_file_mb[kind]
    if file.size > limit * 1024 * 1024:
        raise HTTPException(413, f"{name}: {kind} files are limited to {limit} MB")

    evidence_id, digest = uuid4().hex, hashlib.sha256()
    file.file.seek(0)
    path = folder / f"{evidence_id}.{fmt}"
    with open(path, "xb") as out:
        while chunk := file.file.read(1024 * 1024):
            digest.update(chunk)
            out.write(chunk)
    if kind == "image":
        check_image(path, name)
    else:
        check_playable(path, name, kind)
    return Evidence(
        id=evidence_id, kind=kind, format=fmt, filename=name, size=file.size, sha256=digest.hexdigest()
    )
