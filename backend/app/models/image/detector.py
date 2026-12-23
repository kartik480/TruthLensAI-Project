"""AI-generated image detector: Community Forensics ViT-S/16, fine-tuned on 2026 generators."""

import json
import logging
import math
import os
import threading
import time
from pathlib import Path

from app.core.config import settings

# Must be set before huggingface_hub is imported; its default cache is on the system drive.
os.environ.setdefault("HF_HOME", str(settings.models_dir / "huggingface"))

import timm
import torch
from huggingface_hub import hf_hub_download
from PIL import Image, ImageStat
from safetensors.torch import load_file
from torchvision import transforms as T

log = logging.getLogger("uvicorn.error")

REPO = "Thermostatic/community-forensics-frontier-detector-2026-08"
REVISION = "16db135220b318d811b207db576d90368980b595"
MIN_SIDE = 128
_calibration = json.loads(Path(__file__).with_name("calibration.json").read_text(encoding="utf-8"))

CARD = {
    "model": REPO,
    "revision": REVISION,
    "architecture": "ViT-S/16 at 384 pixels (Community Forensics, CVPR 2025), 21.8M parameters",
    "license": "MIT",
    "low": _calibration["low"],
    "high": _calibration["high"],
    "evaluation": {"dataset": "OpenFakeTiny", "splits": _calibration["splits"]},
    "limitations": [
        "The score covers the whole image. A small AI-generated or edited area inside a real photo is likely to be missed.",
        "Only the central part of the image is examined, after it is resized.",
        "Heavy compression, low resolution and image generators newer than August 2026 lower its accuracy.",
        "Scores for screenshots, diagrams and logos may not be meaningful. Images that are blank or under 128 pixels are not scored.",
        "Photos that were heavily retouched, upscaled or processed by a phone camera can be flagged although they are real.",
        "AI-generated does not mean misleading, and a real photo can accompany a false claim.",
    ],
}

_transform = T.Compose([
    T.Resize(440, T.InterpolationMode.BICUBIC),
    T.CenterCrop(384),
    T.ToTensor(),
    T.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
])  # fmt: skip
_model = None
_lock = threading.Lock()


def _load():
    global _model
    if _model is None:
        path = hf_hub_download(REPO, "model.safetensors", revision=REVISION)
        model = timm.create_model("vit_small_patch16_384", num_classes=1)
        model.load_state_dict(load_file(path))
        _model = model.eval().to("cuda" if torch.cuda.is_available() else "cpu")
    return _model


@torch.inference_mode()
def _logit(x: torch.Tensor) -> tuple[float, str]:
    model = _load()
    device = next(model.parameters()).device.type
    try:
        return model(x.to(device)).item(), device
    except RuntimeError:  # includes CUDA out-of-memory
        if device == "cpu":
            raise
        log.exception("GPU inference failed; using the CPU from now on")
        model.to("cpu")
        torch.cuda.empty_cache()
        return model(x).item(), "cpu"


def verdict(probability: float) -> str:
    if probability >= CARD["high"]:
        return "likely_ai"
    return "likely_not_ai" if probability <= CARD["low"] else "inconclusive"


def predict(image: Image.Image) -> dict:
    # The model gives confident but meaningless scores here: single-color images came out as likely AI.
    if min(image.size) < MIN_SIDE or ImageStat.Stat(image.convert("L")).stddev[0] < 2:
        return {"verdict": "not_scored", "probability": None, "model": REPO, "revision": REVISION}
    with _lock:
        started = time.perf_counter()
        logit, device = _logit(_transform(image).unsqueeze(0))
        seconds = time.perf_counter() - started
    if not math.isfinite(logit):
        raise ValueError("The model returned a non-finite score")
    probability = 1 / (1 + math.exp(-(logit * _calibration["slope"] + _calibration["intercept"])))
    return {
        "verdict": verdict(probability),
        "probability": round(probability, 4),
        "raw_logit": round(logit, 4),
        "device": device,
        "seconds": round(seconds, 3),
        "model": REPO,
        "revision": REVISION,
    }
