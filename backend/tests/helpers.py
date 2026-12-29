import io
import wave

import av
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


def wav(seconds=3.0, amplitude=0.3, rate=22050) -> bytes:
    """A wavering tone, long enough to be scored."""
    t = np.arange(int(seconds * rate)) / rate
    samples = (np.sin(2 * np.pi * 220 * t) * (0.6 + 0.4 * np.sin(2 * np.pi * 3 * t)) * amplitude * 32767).astype("<i2")
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(samples.tobytes())
    return buffer.getvalue()


def mp4(frames=16, sound=False) -> bytes:
    buffer = io.BytesIO()
    with av.open(buffer, "w", format="mp4") as out:
        stream = out.add_stream("mpeg4", rate=8)
        stream.width, stream.height, stream.pix_fmt = 320, 240, "yuv420p"
        track = out.add_stream("aac", rate=16000) if sound else None
        for i in range(frames):
            out.mux(stream.encode(av.VideoFrame.from_image(photo(320, 240, seed=i))))
        out.mux(stream.encode())
        if track:
            tone = (np.sin(np.arange(32000) / 10) * 0.3).astype(np.float32)[None]
            frame = av.AudioFrame.from_ndarray(tone, format="fltp", layout="mono")
            frame.sample_rate = 16000
            out.mux(track.encode(frame))
            out.mux(track.encode())
    return buffer.getvalue()
