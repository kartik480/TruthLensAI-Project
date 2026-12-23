import io

import numpy as np
from PIL import Image

from app.services import analysis


def photo(width=640, height=480, seed=0) -> Image.Image:
    """Smooth shapes plus even sensor-like noise."""
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[:height, :width]
    base = 120 + 60 * np.sin(x / 40) * np.cos(y / 30)
    noise = rng.normal(0, 4, (height, width, 3))
    return Image.fromarray(np.clip(base[..., None] + noise, 0, 255).astype(np.uint8))


def encode(image: Image.Image, fmt="PNG", **options) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, fmt, **options)
    return buffer.getvalue()


PNG = encode(photo(96, 96))


def finish_analysis():
    """The worker is single-threaded, so a no-op finishes only after everything queued before it."""
    analysis._worker.submit(lambda: None).result(timeout=120)
