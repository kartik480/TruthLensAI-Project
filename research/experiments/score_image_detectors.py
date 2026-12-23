"""Score every candidate detector and forensic signal on OpenFakeTiny. See research/README.md.

Usage: python score_image_detectors.py <split> [limit]     (split = parquet file stem)
Writes research/results/image_scores_<split>.csv. Scores are raw logits; higher means more likely AI.
"""

import csv
import io
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
import timm
import torch
from PIL import Image
from safetensors.torch import load_file
from torchvision import transforms as T
from transformers import AutoModelForImageClassification

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from app.models.image.forensics import analyze_forensics  # noqa: E402

MODELS = ROOT / "storage/models/bakeoff"
CLIP = ([0.48145466, 0.4578275, 0.40821073], [0.26862954, 0.26130258, 0.27577711])
IMAGENET = ([0.485, 0.456, 0.406], [0.229, 0.224, 0.225])
BICUBIC, BILINEAR = T.InterpolationMode.BICUBIC, T.InterpolationMode.BILINEAR


def crop440(norm):
    return T.Compose([T.Resize(440, BICUBIC), T.CenterCrop(384), T.ToTensor(), T.Normalize(*norm)])


def square(size, norm, mode):
    return T.Compose([T.Resize((size, size), mode), T.ToTensor(), T.Normalize(*norm)])


def load():
    def hf(name):
        model = AutoModelForImageClassification.from_pretrained(MODELS / name)
        ai = {str(v).lower(): int(k) for k, v in model.config.id2label.items()}
        return model, ai.get("ai", ai.get("artificial"))

    frontier = timm.create_model("vit_small_patch16_384", num_classes=1)
    state = load_file(MODELS / "frontier/model.safetensors")
    frontier.load_state_dict({k.removeprefix("model.").removeprefix("vit."): v for k, v in state.items()})
    out = {
        "community_forensics": (hf("cf")[0], None, crop440(CLIP)),
        "frontier": (frontier, None, crop440(IMAGENET)),
        "ateeqq": (*hf("ateeqq"), square(224, ([0.5] * 3, [0.5] * 3), BILINEAR)),
        "haywoodsloan": (*hf("haywood"), square(256, IMAGENET, BICUBIC)),
    }
    return {k: (m.cuda().eval(), ai, t) for k, (m, ai, t) in out.items()}


def web_view(image):
    image = image.copy()
    image.thumbnail((768, 768), Image.Resampling.BILINEAR)
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=60)
    return Image.open(buffer).convert("RGB")


def prepare(row, tfs):
    raw = Image.open(io.BytesIO(row["image"]["bytes"]))
    fmt = {"JPEG": "jpg", "MPO": "jpg"}.get(raw.format, raw.format.lower())
    image = raw.convert("RGB")
    views = {"original": image, "web": web_view(image)}
    small = image.copy()
    small.thumbnail((1024, 1024))
    f = analyze_forensics(small, fmt)
    signals = {
        "noise_outliers": f["noise"]["outliers"],
        "compression_outliers": f["compression"]["outliers"],
        "spectral_peak": f["spectral_peak"],
    } if f["available"] else {}
    meta = {"label": int(row["label"] == "fake"), "generator": row["model"] or "", "format": fmt, "width": image.width, "height": image.height}
    return meta | signals, {(v, k): t(im) for v, im in views.items() for k, t in tfs.items()}


@torch.inference_mode()
def main(split, limit=10**9):
    models = load()
    tfs = {k: t for k, (_, _, t) in models.items()}
    rows, done = [], 0
    file = pq.ParquetFile(ROOT / f"research/datasets/openfake-tiny/{split}.parquet")
    with ThreadPoolExecutor(6) as pool:
        for batch in file.iter_batches(16, columns=["image", "label", "model"]):
            metas, tensors = zip(*pool.map(lambda r: prepare(r, tfs), batch.to_pylist()))
            for view, name in tensors[0]:
                model, ai, _ = models[name]
                x = torch.stack([t[view, name] for t in tensors]).cuda()
                with torch.autocast("cuda", torch.float16):
                    y = model(x)
                y = (y if torch.is_tensor(y) else y.logits).float()
                y = y[:, 0] if ai is None else y[:, ai] - y[:, 1 - ai]
                for m, v in zip(metas, y.tolist()):
                    m[f"{name}:{view}"] = round(v, 4)
            rows += metas
            done += len(metas)
            if done >= limit:
                break
    out = ROOT / f"research/results/image_scores_{split}.csv"
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, max(rows, key=len).keys())
        w.writeheader()
        w.writerows(rows)
    print(split, len(rows), "labels", np.bincount([r["label"] for r in rows]), "peak VRAM MB", torch.cuda.max_memory_allocated() // 2**20)


if __name__ == "__main__":
    main(sys.argv[1], *map(int, sys.argv[2:]))
