"""Set the image-claim cut-offs on half of the captioned OpenFakeTiny real photos and check them on the other half.

A photo's own caption (first sentence) is the matching text; the caption of every other photo is a mismatch. Captions
were written by the dataset's authors or a model, not reviewed by a person, so this is a development check, not an
evaluation. Wikimedia candidates are not used, so the planned human-reviewed test stays unseen.
Usage: python fit_match_cutoffs.py     Writes backend/app/models/image/match_cutoffs.json
"""

import io
import json
import re
import sys
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from app.models.image import understanding  # noqa: E402


def scores(part):
    rows = pq.read_table(ROOT / "research/datasets/openfake-tiny/core-validation.parquet", columns=["image", "prompt", "label"]).to_pylist()
    rows = [r for r in rows if r["label"] == "real" and r["prompt"]][part::2]
    texts = [re.split(r"(?<=[.!?])\s", r["prompt"].strip())[0][:200] for r in rows]
    parts = []
    for i in range(0, len(rows), 10):
        images = [Image.open(io.BytesIO(r["image"]["bytes"])).convert("RGB") for r in rows[i : i + 10]]
        parts.append(understanding.similarities(images, texts))
    s = np.concatenate(parts)
    same = np.array([[a == b for b in texts] for a in texts])
    return s[np.eye(len(s), dtype=bool)], s[~same]


def shares(own, other, low, high):
    r = lambda a: {"related": round(float((a >= high).mean()), 4), "unclear": round(float(((a >= low) & (a < high)).mean()), 4), "unrelated": round(float((a < low).mean()), 4)}  # noqa: E731
    return {"photos": len(own), "own_caption": r(own), "other_photo_caption": r(other)}


own, other = scores(0)
# At least 95% of mismatches fall below the lower cut-off and at most 0.5% reach the upper one. The gap between is
# "unclear", because wrongly calling a genuine picture unrelated is the more harmful error.
low, high = (round(float(np.quantile(other, q)), 3) for q in (0.95, 0.995))
test = shares(*scores(1), low, high)
out = {"related_from": high, "unrelated_below": low, "development_check": {
    "dataset": "OpenFakeTiny real photos with captions (not human-reviewed)", "fitted_half": shares(own, other, low, high), "checked_half": test}}
assert low <= high
(ROOT / "backend/app/models/image/match_cutoffs.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
print(json.dumps(out, indent=1))
