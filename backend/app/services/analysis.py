import hashlib
import io
import logging
from concurrent.futures import ThreadPoolExecutor

from PIL import Image, ImageOps
from sqlalchemy import select

from app.database.models import Evidence, ImageAnalysis, Investigation
from app.database.session import SessionLocal
from app.models.audio import speech
from app.models.image import detector, forensics
from app.models.video import frames
from app.services.uploads import evidence_path

log = logging.getLogger("uvicorn.error")

# One worker: the GPU has 4 GB, so images are analyzed strictly one after another.
_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="analysis")


def submit(function, *args):
    """Run any GPU work on the single media worker."""
    return _worker.submit(function, *args)


def call(function, *args, timeout: float):
    """Run GPU work and wait for it. After a timeout, work still in the queue is dropped, because nobody will read it."""
    future = submit(function, *args)
    try:
        return future.result(timeout)
    finally:
        future.cancel()  # does nothing once the work has started


def enqueue(investigation_id: str):
    return submit(run, investigation_id)


def resume_unfinished():
    """Queue media investigations that a restart interrupted or that predate the analysis of their file type."""
    with SessionLocal() as db:
        ids = db.scalars(
            select(Investigation.id)
            .where(Investigation.status.in_(("pending", "processing")))
            .where(Investigation.evidence.any())
            .order_by(Investigation.created_at)
        ).all()
    for investigation_id in ids:
        enqueue(investigation_id)


def shutdown():
    _worker.shutdown(wait=True, cancel_futures=True)


def analyze_image(evidence: Evidence) -> dict:
    data = evidence_path(evidence).read_bytes()
    with Image.open(io.BytesIO(data)) as image:
        integrity = forensics.check_integrity(
            image, data, evidence.format, hashlib.sha256(data).hexdigest() == evidence.sha256
        )
        metadata = forensics.read_metadata(image, data)
        rgb = image.convert("RGB")
    return {
        "metadata": metadata,
        "integrity": integrity,
        "forensics": forensics.analyze_forensics(rgb, evidence.format),
        "detector": detector.predict(ImageOps.exif_transpose(rgb)),
    }


def frames_dir(evidence: Evidence):
    return evidence_path(evidence).with_suffix(".frames")


def analyze(evidence: Evidence) -> dict:
    path = evidence_path(evidence)
    if evidence.kind == "image":
        return analyze_image(evidence)
    if evidence.kind == "audio":
        return speech.analyze(path)
    findings = frames.analyze(path, frames_dir(evidence))
    try:
        findings["audio_track"] = speech.analyze(path)
    except Exception:  # the frame findings are still useful without the sound
        log.exception("Audio track analysis failed for evidence %s", evidence.id)
        findings["audio_track"] = None
        findings["audio_error"] = "The sound could not be analyzed."
    return findings


def run(investigation_id: str):
    with SessionLocal() as db:
        investigation = db.get(Investigation, investigation_id)
        investigation.status = "processing"
        db.commit()
        failed = False
        for evidence in investigation.evidence:
            if evidence.analysis:
                continue
            try:
                findings, error = analyze(evidence), None
            except Exception as exc:
                log.exception("Analysis failed for evidence %s", evidence.id)
                findings, error, failed = None, f"Analysis failed ({type(exc).__name__}). See the server log.", True
            evidence.analysis = ImageAnalysis(findings=findings, error=error)
            db.commit()
        failed = failed or any(e.analysis and e.analysis.error for e in investigation.evidence)
        investigation.status = "failed" if failed else "completed"
        db.commit()
