"""Frame-based video check: OpenCV frames, YuNet faces, and the image detector on each sampled frame.

This is not temporal deepfake detection. Nothing here looks at motion, lip sync or changes between frames.
"""

import os
import statistics
import threading
from pathlib import Path

from app.core.config import settings

os.environ.setdefault("HF_HOME", str(settings.models_dir / "huggingface"))

import cv2
from huggingface_hub import hf_hub_download
from PIL import Image

from app.models.image import detector

FACES = {"model": "opencv/face_detection_yunet", "revision": "3cc26e7f1014a5ee5d74a42acee58bafc9d0a310"}
FRAMES = 12
MAX_SIDE = 1280
CARD = {
    "method": "frame-based prototype",
    "detector": f"{detector.REPO}@{detector.REVISION[:8]}",
    "faces": f"{FACES['model']}@{FACES['revision'][:8]}",
    "limitations": [
        "Frame-based prototype. It does not examine motion, lip sync or consistency between frames, so it is not full deepfake detection.",
        f"Only {FRAMES} frames, spread evenly over the video, are examined.",
        "The frame detector was built for whole AI-generated images. Face swaps and lip-sync edits inside real footage were not tested and may be missed.",
        "Its cut-offs were set on still images. Video compression can change the scores.",
        "Face boxes only show where faces are. Nobody is identified.",
    ],
}
_faces = None
_lock = threading.Lock()


def _count_faces(frame) -> list[dict]:
    global _faces
    with _lock:
        if _faces is None:
            path = hf_hub_download(FACES["model"], "face_detection_yunet_2023mar.onnx", revision=FACES["revision"])
            _faces = cv2.FaceDetectorYN.create(path, "", (320, 320), 0.8)
        height, width = frame.shape[:2]
        _faces.setInputSize((width, height))
        found = _faces.detect(frame)[1]
    return [{"box": [round(float(v)) for v in f[:4]], "score": round(float(f[-1]), 3)} for f in (found if found is not None else [])]


def _sample(path: Path):
    """Yield (seconds, frame) for evenly spaced frames."""
    video = cv2.VideoCapture(str(path))
    try:
        fps = video.get(cv2.CAP_PROP_FPS)
        fps = fps if 1 <= fps <= 240 else 25.0
        total = int(video.get(cv2.CAP_PROP_FRAME_COUNT))
        if total <= 0:  # some WebM files carry no frame count
            total = 0
            while total < 100_000 and video.grab():
                total += 1
            video.release()
            video.open(str(path))
        wanted = sorted({int((i + 0.5) * total / FRAMES) for i in range(FRAMES)})
        for index in wanted:
            video.set(cv2.CAP_PROP_POS_FRAMES, index)
            ok, frame = video.read()
            if ok:
                scale = MAX_SIDE / max(frame.shape[:2])
                yield index / fps, total / fps, cv2.resize(frame, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA) if scale < 1 else frame
    finally:
        video.release()


class TooLarge(ValueError):
    pass


def check(path: Path):
    """Raise ValueError unless at least one frame can be decoded, or TooLarge before decoding a huge one."""
    video = cv2.VideoCapture(str(path))
    try:
        if video.get(cv2.CAP_PROP_FRAME_WIDTH) * video.get(cv2.CAP_PROP_FRAME_HEIGHT) > settings.max_video_megapixels * 1_000_000:
            raise TooLarge
        if not video.isOpened() or not video.read()[0]:
            raise ValueError("no readable video frames")
    finally:
        video.release()


def summarize(frames: list[dict]) -> dict:
    scored = [f for f in frames if f["probability"] is not None]
    flagged = [f["index"] for f in scored if f["verdict"] == "likely_ai"]
    clear = sum(f["verdict"] == "likely_not_ai" for f in scored)
    if not scored:
        verdict, why = "not_scored", "No sampled frame could be scored."
    elif len(flagged) * 2 >= len(scored):
        verdict, why = "likely_ai", f"{len(flagged)} of {len(scored)} scored frames look AI-generated."
    elif not flagged and clear * 2 > len(scored):
        verdict, why = "likely_not_ai", f"None of {len(scored)} scored frames was flagged, and {clear} scored clearly low."
    else:
        verdict, why = "inconclusive", f"{len(flagged)} of {len(scored)} scored frames were flagged, which is too few to decide either way."
    return {
        "verdict": verdict, "reason": why, "suspicious_frames": flagged, "frames_scored": len(scored),
        "median_probability": round(statistics.median(f["probability"] for f in scored), 4) if scored else None,
        "highest_probability": max((f["probability"] for f in scored), default=None),
    }


def analyze(path: Path, out_dir: Path) -> dict:
    out_dir.mkdir(exist_ok=True)
    frames, duration, size = [], 0.0, None
    for index, (seconds, duration, frame) in enumerate(_sample(path)):
        size = [frame.shape[1], frame.shape[0]]
        result = detector.predict(Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)))
        # imencode, because OpenCV cannot write to every Windows path.
        (out_dir / f"{index}.jpg").write_bytes(cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 85])[1].tobytes())
        frames.append({"index": index, "seconds": round(seconds, 2), "verdict": result["verdict"],
                       "probability": result["probability"], "faces": _count_faces(frame)})
    if not frames:
        raise ValueError("No frame could be decoded")
    return {"duration_seconds": round(duration, 2), "frame_size": size, "summary": summarize(frames), "frames": frames, "card": CARD}
