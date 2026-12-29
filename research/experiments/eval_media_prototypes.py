"""Development checks for the video frame check and the synthetic-voice check. Not a benchmark: small samples, no human review.

    ..\\..\\backend\\.venv\\Scripts\\python eval_media_prototypes.py --out ..\\results\\media_prototype_check.json

Audio needs datasets/audio-check: 40 LibriSpeech clips (hf-internal-testing/librispeech_asr_dummy, first 40 rows), the same
sentences spoken by facebook/mms-tts-eng (40, unseeded, so new ones would differ) and by the Windows SAPI default voice (20).
Video needs datasets/openfake-tiny/core-test.parquet: the first 36 real and first 36 AI images, each shown for a quarter second.
"""

import argparse
import hashlib
import io
import json
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

import av
import pyarrow.parquet as pq
import torch
from PIL import Image

from app.models.audio import speech
from app.models.image import detector
from app.models.video import frames

DATA = ROOT / "research" / "datasets"
GROUPS = {"real": "LibriSpeech, genuine", "fake": "facebook/mms-tts-eng, neural voice", "sapi": "Windows SAPI, older computer voice"}


def audio() -> dict:
    out = {}
    for prefix, source in GROUPS.items():
        files = sorted((DATA / "audio-check").glob(f"{prefix}*.wav"))
        found = [speech.analyze(f)["detector"] for f in files]
        out[prefix] = {
            "source": source, "clips": len(files), "flagged": sum(d["verdict"] == "likely_synthetic" for d in found),
            "scores": [d["score"] for d in found], "sha256_of_all": hashlib.sha256(b"".join(f.read_bytes() for f in files)).hexdigest(),
        }
    return out


def video(folder: Path) -> dict:
    rows, out = pq.read_table(DATA / "openfake-tiny" / "core-test.parquet", columns=["image", "label"]).to_pylist(), {}
    for label in ("real", "fake"):
        path = folder / f"{label}.mp4"
        with av.open(str(path), "w") as clip:
            stream = clip.add_stream("libx264", rate=4)
            stream.width = stream.height = 640
            stream.pix_fmt, stream.bit_rate = "yuv420p", 1_500_000
            for row in [r for r in rows if r["label"] == label][:36]:
                picture = Image.open(io.BytesIO(row["image"]["bytes"])).convert("RGB").resize((640, 640))
                clip.mux(stream.encode(av.VideoFrame.from_image(picture)))
            clip.mux(stream.encode())
        out[label] = {"images_in_clip": 36, "summary": frames.analyze(path, folder / label)["summary"]}
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error(f"{args.out} exists; earlier results are never overwritten")
    with tempfile.TemporaryDirectory() as folder:
        result = {
            "status": "development check, not a benchmark", "evaluated_at": datetime.now(timezone.utc).isoformat(),
            "device": torch.cuda.get_device_name() if torch.cuda.is_available() else "cpu",
            "models": {"audio": f"{speech.REPO}@{speech.REVISION}", "frames": f"{detector.REPO}@{detector.REVISION}"},
            "audio_flag_from": speech.FLAG, "audio": audio(), "video": video(Path(folder)),
        }
    args.out.write_text(json.dumps(result, indent=1), encoding="utf-8")
    print({k: (v["flagged"], v["clips"]) for k, v in result["audio"].items()}, {k: v["summary"]["reason"] for k, v in result["video"].items()})
