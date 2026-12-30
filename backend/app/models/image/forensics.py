"""Metadata, integrity and forensic checks. Results are observations, never proof of manipulation."""

import io
from pathlib import Path

import numpy as np
from PIL import ExifTags, Image, ImageFilter

MAX_TEXT = 300
GRID = 16
OUTLIER_Z = 6.0
EXIF_TAGS = (
    "Make", "Model", "LensModel", "Software", "Artist", "Copyright", "DateTime", "DateTimeOriginal",
    "DateTimeDigitized", "ExposureTime", "FNumber", "ISOSpeedRatings", "FocalLength", "Orientation",
)  # fmt: skip
GENERATORS = ("stable diffusion", "midjourney", "dall-e", "dall·e", "firefly", "comfyui", "novelai", "invokeai", "flux")
EDITORS = ("photoshop", "gimp", "lightroom", "affinity", "snapseed", "pixelmator", "canva", "picsart", "facetune")


def _clean(value) -> str:
    if isinstance(value, bytes):
        value = value.decode("utf-8", "replace")
    return str(value).replace("\0", "").strip()[:MAX_TEXT]


def _note(level: str, text: str) -> dict:
    return {"level": level, "text": text}


def read_metadata(image: Image.Image, data: bytes) -> dict:
    exif = image.getexif()
    raw = {**exif, **exif.get_ifd(ExifTags.IFD.Exif)}
    named = {ExifTags.TAGS.get(tag, str(tag)): value for tag, value in raw.items()}
    fields = {tag: text for tag in EXIF_TAGS if tag in named and (text := _clean(named[tag]))}
    if exif.get_ifd(ExifTags.IFD.GPSInfo):
        fields["GPS"] = "Location recorded"
    embedded = {str(k)[:60]: _clean(v) for k, v in getattr(image, "text", {}).items()}

    notes = []
    if not fields:
        notes.append(_note("info", "No EXIF metadata. Messaging apps, social networks and screenshots routinely remove it, so this is not evidence of manipulation."))
    elif not ("Make" in fields or "Model" in fields):
        notes.append(_note("info", "Metadata exists but names no camera."))

    source = " ".join([fields.get("Software", ""), fields.get("Artist", ""), *embedded.values()]).lower()
    if found := [g for g in GENERATORS if g in source]:
        notes.append(_note("notable", f"Metadata mentions an image generator: {', '.join(found)}. Metadata can be edited, so treat this as a lead."))
    if embedded.keys() & {"parameters", "prompt", "workflow"}:
        notes.append(_note("notable", "Contains embedded text fields that image generation tools commonly write (prompt or workflow)."))
    if found := [e for e in EDITORS if e in source]:
        notes.append(_note("notable", f"Metadata mentions editing software: {', '.join(found)}. This includes routine edits such as cropping."))
    # XMP keeps the IPTC source type as plain text, so a byte search avoids an XML parser on untrusted input.
    if b"trainedAlgorithmicMedia" in data:
        notes.append(_note("notable", "An IPTC tag declares that generative AI was used."))
    if b"c2pa" in data and b"jumb" in data:
        notes.append(_note("info", "Content Credentials (C2PA) appear to be present. Their signature has not been verified."))
    taken, modified = fields.get("DateTimeOriginal"), fields.get("DateTime")
    if taken and modified and taken != modified:
        notes.append(_note("info", f"Capture time ({taken}) differs from last-modified time ({modified}). The file was re-saved after capture."))
    return {"exif": fields, "embedded_text": embedded, "notes": notes}


def _end_of_image(data: bytes, fmt: str) -> int:
    if fmt == "png":
        pos = 8
        while pos + 12 <= len(data):
            kind = data[pos + 4 : pos + 8]
            pos += 12 + int.from_bytes(data[pos : pos + 4], "big")
            if kind == b"IEND":
                return pos
    if fmt == "webp":
        return 8 + int.from_bytes(data[4:8], "little")
    if fmt == "jpg":
        return data.rfind(b"\xff\xd9") + 2
    return len(data)


def jpeg_quality(tables: dict) -> int | None:
    """Closest libjpeg quality setting; cameras with custom tables only match approximately."""
    if not tables:
        return None
    # Mean of the standard luminance table (57.625) scaled the way libjpeg does.
    scale = np.mean(tables[0]) / 57.625 * 100
    quality = (200 - scale) / 2 if scale <= 100 else 5000 / scale
    return int(np.clip(round(quality), 1, 100))


def check_integrity(image: Image.Image, data: bytes, fmt: str, hash_matches: bool) -> dict:
    trailing = max(0, len(data) - _end_of_image(data, fmt))
    notes = [
        _note("info", "The stored file matches the SHA-256 recorded at upload.")
        if hash_matches
        else _note("notable", "The stored file no longer matches the SHA-256 recorded at upload.")
    ]
    if trailing > 16:
        notes.append(_note("notable", f"{trailing:,} bytes follow the end of the image. Some phones store extra data here, but it can also be hidden content."))
    return {
        "hash_matches": hash_matches,
        "width": image.width,
        "height": image.height,
        "format": fmt,
        "mode": image.mode,
        "jpeg_quality": jpeg_quality(getattr(image, "quantization", {})),
        "progressive": bool(image.info.get("progressive")),
        "trailing_bytes": trailing,
        "notes": notes,
    }


def _cells(values: np.ndarray) -> np.ndarray:
    """Average a per-pixel map into a GRID x GRID map."""
    h, w = (n - n % GRID for n in values.shape)
    return values[:h, :w].reshape(GRID, h // GRID, GRID, w // GRID).mean(axis=(1, 3))


def _region_map(values: np.ndarray, detail: np.ndarray) -> dict:
    """Score how far each cell sits from the image norm once its amount of visual detail is accounted for."""
    y, x = np.log(_cells(values) + 0.05), np.log(_cells(detail) + 0.05)
    # Median of pairwise slopes: a least-squares line bends toward a spliced patch and hides it.
    i, j = np.triu_indices(x.size, 1)
    dx, dy = x.flat[i] - x.flat[j], y.flat[i] - y.flat[j]
    usable = np.abs(dx) > 1e-3
    slope = float(np.median(dy[usable] / dx[usable])) if usable.any() else 0.0
    residual = y - slope * x
    residual -= np.median(residual)
    # The floor keeps flat synthetic images from turning rounding noise into outliers.
    spread = max(1.4826 * float(np.median(np.abs(residual))), 0.05)
    z = np.abs(residual) / spread
    return {"cells": np.round(z.astype(float), 1).tolist(), "outliers": int((z > OUTLIER_Z).sum())}


def grid_strength(gray: np.ndarray) -> tuple[float, int]:
    """Strength and offset of 8-pixel column edges left by JPEG blocks; about 1 means none."""
    step = np.abs(np.diff(gray, axis=1)).mean(axis=0)
    phases = np.array([step[p::8].mean() for p in range(8)])
    peak = int(phases.argmax())
    return float(phases[peak] / (np.median(phases) + 1e-6)), (peak + 1) % 8


def spectral_peak(residual: np.ndarray) -> float:
    """Strongest isolated frequency in the noise, relative to typical; generator upsampling can leave such peaks."""
    side = 256
    rows, cols = residual.shape[0] // side, residual.shape[1] // side
    if not rows or not cols:
        return 0.0
    tiles = residual[: rows * side, : cols * side].reshape(rows, side, cols, side).swapaxes(1, 2).reshape(-1, side, side)
    # shortcut: 16 evenly spaced tiles bound the cost on large photos, raise it if peaks prove useful
    tiles = tiles[np.linspace(0, len(tiles) - 1, min(16, len(tiles))).astype(int)]
    window = np.outer(np.hanning(side), np.hanning(side))
    power = np.mean([np.abs(np.fft.rfft2(t * window)) for t in tiles], axis=0)[8:-8, 8:]
    return float(np.log2((power.max() + 1e-6) / (np.median(power) + 1e-6)))


def analyze_forensics(rgb: Image.Image, fmt: str) -> dict:
    if min(rgb.size) < 64:
        return {"available": False, "notes": [_note("info", "The image is too small for forensic checks (64 pixels minimum).")]}
    gray_image = rgb.convert("L")
    # Each full-size array takes 4 bytes a pixel (200 MB at 50 megapixels), so every one is dropped once it is used.
    gy, gx = np.gradient(np.asarray(gray_image.filter(ImageFilter.GaussianBlur(2)), np.float32))
    detail = np.abs(gx, out=gx)
    detail += np.abs(gy, out=gy)
    del gx, gy
    gray = np.asarray(gray_image, np.float32)
    residual = gray - np.asarray(gray_image.filter(ImageFilter.MedianFilter(3)), np.float32)
    peak = spectral_peak(residual)
    noise = _region_map(np.abs(residual, out=residual), detail)
    del residual

    buffer = io.BytesIO()
    gray_image.save(buffer, "JPEG", quality=90)
    recompression = gray - np.asarray(Image.open(buffer), np.float32)
    compression = _region_map(np.abs(recompression, out=recompression), detail)
    del recompression, detail
    strength, offset = grid_strength(gray)

    notes = []
    # Rates are the share of real OpenFakeTiny test images with at least one outlier (research/README.md).
    for name, region, rate in (("noise level", noise, "12 to 20%"), ("compression error", compression, "20 to 24%")):
        if region["outliers"]:
            notes.append(_note("notable", f"{region['outliers']} of {GRID * GRID} regions have an unusual {name} for their amount of detail. Splicing can cause this, and so can blur, flat sky, text or retouching: {rate} of unaltered test photos show it too."))
    if strength > 1.15 and fmt == "png":
        notes.append(_note("info", "A lossless file shows JPEG block edges, so the picture was JPEG-compressed earlier."))
    if strength > 1.15 and offset:
        notes.append(_note("info", "JPEG block edges are out of line with the image border. The picture was probably cropped after an earlier compression."))
    if not notes:
        notes.append(_note("info", "No unusual noise or compression pattern found. Careful edits can leave none."))
    return {
        "available": True,
        "noise": noise,
        "compression": compression,
        "block_grid_strength": round(strength, 3),
        "block_grid_offset": offset,
        "spectral_peak": round(peak, 2),
        "notes": notes,
    }
