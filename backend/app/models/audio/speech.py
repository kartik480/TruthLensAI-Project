"""Synthetic-speech check (wav2vec 2.0) plus plain acoustic measurements. Low scores never mean a voice is genuine."""

import logging
import os
import statistics
import threading
from math import gcd
from pathlib import Path

from app.core.config import settings

os.environ.setdefault("HF_HOME", str(settings.models_dir / "huggingface"))

import av
import numpy as np
import torch

log = logging.getLogger("uvicorn.error")

REPO = "Gustking/wav2vec2-large-xlsr-deepfake-audio-classification"
REVISION = "f7050b586236dc910d1157f430def2d0647b02b4"
RATE = 16_000
WINDOW = 8 * RATE
MAX_WINDOWS = 6
MAX_SECONDS = 600
SILENCE = 0.003
FLAG = 0.85  # set on the development clips in CARD, above every genuine one; not an independent test
CARD = {
    "model": REPO,
    "revision": REVISION,
    "license": "Apache-2.0",
    "flag_from": FLAG,
    "limitations": [
        "Prototype. In a small development check it flagged 12 of 20 older computer voices but missed all 40 modern AI voices tested.",
        "A low score is not a sign that a voice is genuine, so the result is only ever flagged or inconclusive.",
        "The model was trained on speech. Scores for music or noise have no meaning.",
        "The score is the model's output, not a calibrated probability.",
        f"Up to {MAX_WINDOWS} sections of 8 seconds, from the first {MAX_SECONDS // 60} minutes, are scored.",
    ],
}
_model = None
_lock = threading.Lock()


def decode(path: Path, max_seconds: int = MAX_SECONDS) -> tuple[np.ndarray, int] | None:
    """Mono samples at 16 kHz and the file's own sample rate, or None when there is no audio track."""
    with av.open(str(path)) as container:
        if not container.streams.audio:
            return None
        stream = container.streams.audio[0]
        resampler = av.AudioResampler("s16", "mono", RATE)
        parts, total = [], 0
        for frame in container.decode(stream):
            for part in resampler.resample(frame):
                parts.append(part.to_ndarray()[0])
                total += len(parts[-1])
            if total >= max_seconds * RATE:
                break
        native = stream.rate
    if not parts:
        raise ValueError("no readable audio")
    return np.concatenate(parts)[: max_seconds * RATE].astype(np.float32) / 32768, native


def check(path: Path):
    """Raise unless some audio can be decoded."""
    if decode(path, 1) is None:
        raise ValueError("no audio track")


def features(samples: np.ndarray, native: int) -> dict:
    blocks = samples[: len(samples) // 400 * 400].reshape(-1, 400)
    level = np.sqrt((blocks**2).mean(axis=1)) if len(blocks) else np.zeros(1)
    spectrum = (np.abs(np.fft.rfft(blocks * np.hanning(400), axis=1)) ** 2).mean(axis=0) if len(blocks) else np.zeros(201)
    freqs, power = np.fft.rfftfreq(400, 1 / RATE), spectrum.sum()
    peaks = [float(np.abs(p).max(initial=0)) for p in np.array_split(samples, 160)]
    return {
        "duration_seconds": round(len(samples) / RATE, 2), "sample_rate": native,
        "level_rms": round(float(np.sqrt((samples**2).mean())), 4), "peak": round(float(np.abs(samples).max()), 4),
        "clipped_share": round(float((np.abs(samples) >= 0.999).mean()), 5),
        "silent_share": round(float((level < SILENCE).mean()), 3),
        "spectral_centroid_hz": round(float((freqs * spectrum).sum() / power)) if power else None,
        "rolloff_85_hz": round(float(freqs[np.searchsorted(np.cumsum(spectrum), 0.85 * power)])) if power else None,
        "zero_crossing_rate": round(float((np.diff(np.signbit(samples).astype(np.int8)) != 0).mean()), 4),
        "waveform": [round(p, 3) for p in peaks],
    }


def _load():
    global _model
    if _model is None:
        from transformers import AutoModelForAudioClassification

        cuda = torch.cuda.is_available()
        model = AutoModelForAudioClassification.from_pretrained(REPO, revision=REVISION, dtype=torch.float16 if cuda else torch.float32)
        _model = model.eval().to("cuda" if cuda else "cpu")
    return _model


@torch.inference_mode()
def score(window: np.ndarray) -> float:
    """Model score for synthetic speech, 0 to 1."""
    x = torch.from_numpy((window - window.mean()) / np.sqrt(window.var() + 1e-7))[None]
    with _lock:
        model = _load()
        try:
            logits = model(x.to(model.device, model.dtype)).logits
        except RuntimeError:  # includes CUDA out-of-memory
            if model.device.type == "cpu":
                raise
            log.exception("GPU inference failed; using the CPU from now on")
            model.to("cpu", torch.float32)
            torch.cuda.empty_cache()
            logits = model(x.float()).logits
    fake = next(int(i) for i, name in model.config.id2label.items() if name == "fake")
    value = float(logits.float().softmax(-1)[0, fake])
    if value != value:
        raise ValueError("The model returned a non-finite score")
    return value


def analyze(path: Path) -> dict | None:
    decoded = decode(path)
    if decoded is None:
        return None
    samples, native = decoded
    starts = list(range(0, max(len(samples) - RATE, 1), WINDOW))
    if len(starts) > MAX_WINDOWS:
        starts = [starts[round(i * (len(starts) - 1) / (MAX_WINDOWS - 1))] for i in range(MAX_WINDOWS)]
    windows = []
    for start in starts:
        part = samples[start : start + WINDOW]
        if len(part) >= RATE and np.sqrt((part**2).mean()) >= SILENCE:
            windows.append({"start": round(start / RATE, 1), "score": round(score(part), 4)})
    median = round(statistics.median(w["score"] for w in windows), 4) if windows else None
    if median is None:
        verdict, why = "not_scored", "There is less than one second of audible sound to score."
    elif median >= FLAG:
        verdict, why = "likely_synthetic", f"The median score over {len(windows)} section(s) is {median}, at or above the {FLAG} cut-off."
    else:
        verdict, why = "inconclusive", f"The median score over {len(windows)} section(s) is {median}, below the {FLAG} cut-off. This does not show that the voice is genuine."
    return {"detector": {"verdict": verdict, "score": median, "reason": why, "windows": windows}, "features": features(samples, native), "card": CARD}
