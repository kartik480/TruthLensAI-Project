"""Image-to-claim similarity with SigLIP 2. Never feeds, or reads from, the AI-generation detector."""

import json
import logging
import os
import re
import threading
import time
from pathlib import Path

from app.core.config import settings

# Must be set before huggingface_hub is imported; its default cache is on the system drive.
os.environ.setdefault("HF_HOME", str(settings.models_dir / "huggingface"))

import torch
from PIL import Image

log = logging.getLogger("uvicorn.error")

REPO = "google/siglip2-base-patch16-224"
REVISION = "75de2d55ec2d0b4efc50b3e9ad70dba96a7b2fa2"
_cutoffs = json.loads(Path(__file__).with_name("match_cutoffs.json").read_text(encoding="utf-8"))

CARD = {
    "model": REPO,
    "revision": REVISION,
    "license": "Apache-2.0",
    "related_from": _cutoffs["related_from"],
    "unrelated_below": _cutoffs["unrelated_below"],
    "development_check": _cutoffs["development_check"],
    "limitations": [
        "Related means the picture and the text share a topic. It never means the claim is true.",
        "The model cannot see where or when a picture was taken. Place and date come only from the file's metadata.",
        "The cut-offs come from development samples, not from human-reviewed image-claim pairs. Treat every result as provisional.",
        "The score is a similarity, not a probability.",
    ],
}

_loaded = None
_lock = threading.Lock()


def _load():
    global _loaded
    if _loaded is None:
        from transformers import AutoModel, AutoProcessor

        cuda = torch.cuda.is_available()
        model = AutoModel.from_pretrained(REPO, revision=REVISION, dtype=torch.float16 if cuda else torch.float32)
        _loaded = AutoProcessor.from_pretrained(REPO, revision=REVISION), model.eval().to("cuda" if cuda else "cpu")
    return _loaded


@torch.inference_mode()
def _embed(images: list[Image.Image], texts: list[str]):
    processor, model = _load()
    # SigLIP 2 was trained on lowercased text padded to 64 tokens; other padding shifts the scores.
    inputs = processor(
        images=images, text=[t.lower() for t in texts], padding="max_length", max_length=64, truncation=True, return_tensors="pt"
    )

    def forward():
        out = model(**{k: v.to(model.device, model.dtype) if v.is_floating_point() else v.to(model.device) for k, v in inputs.items()})
        return [torch.nn.functional.normalize(e.float().cpu(), dim=-1) for e in (out.image_embeds, out.text_embeds)]

    try:
        return forward()
    except RuntimeError:  # includes CUDA out-of-memory
        if model.device.type == "cpu":
            raise
        log.exception("GPU inference failed; using the CPU from now on")
        model.to("cpu", torch.float32)
        torch.cuda.empty_cache()
        return forward()


def similarities(images: list[Image.Image], texts: list[str]):
    """Cosine similarity, one row per image and one column per text."""
    with _lock:
        image, text = _embed([i.convert("RGB") for i in images], texts)
    return (image @ text.T).numpy()


def relation(similarity: float) -> str:
    if similarity >= CARD["related_from"]:
        return "related"
    return "unrelated" if similarity < CARD["unrelated_below"] else "unclear"


def match(image: Image.Image, claims: list[str]) -> list[dict]:
    started = time.perf_counter()
    row = similarities([image], claims)[0]
    if not all(map(lambda s: s == s, row)):
        raise ValueError("The model returned a non-finite score")
    seconds = round(time.perf_counter() - started, 3)
    return [
        {"claim": c, "similarity": round(float(s), 4), "relation": relation(float(s)), "seconds": seconds,
         "device": _loaded[1].device.type if _loaded else "test"}
        for c, s in zip(claims, row)
    ]


def claim_years(text: str) -> list[int]:
    return sorted({int(y) for y in re.findall(r"\b(1[89]\d\d|20\d\d)\b", text)})
