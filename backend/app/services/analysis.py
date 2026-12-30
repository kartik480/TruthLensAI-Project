import hashlib
import io
import logging
import threading
from concurrent.futures import ThreadPoolExecutor

from PIL import Image, ImageOps
from sqlalchemy import select

from app.database.models import Evidence, ImageAnalysis, Investigation
from app.database.session import SessionLocal
from app.models.audio import speech
from app.models.image import detector, forensics
from app.models.video import frames, temporal
from app.services import credentials
from app.services.uploads import evidence_path

log = logging.getLogger("uvicorn.error")

# One worker: the GPU has 4 GB, so images are analyzed strictly one after another.
_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="analysis")
_stopping = threading.Event()
MAX_CRASHES = 2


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
    _stopping.clear()
    with SessionLocal() as db:
        ids = db.scalars(
            select(Investigation.id)
            .where(Investigation.status.in_(("pending", "processing")))
            .where(Investigation.evidence.any())
            .order_by(Investigation.created_at)
        ).all()
    for investigation_id in ids:
        enqueue(investigation_id)


def request_stop():
    _stopping.set()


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
        findings = analyze_image(evidence)
    elif evidence.kind == "audio":
        findings = speech.analyze(path)
    else:
        findings = analyze_video(evidence)
    return findings and findings | {"credentials": credentials.read(path)}


def analyze_video(evidence: Evidence) -> dict:
    path = evidence_path(evidence)
    findings = frames.analyze(path, frames_dir(evidence)) | {"temporal": temporal.analyze(path)}
    try:
        findings["audio_track"] = speech.analyze(path)
    except Exception:  # the frame findings are still useful without the sound
        log.exception("Audio track analysis failed for evidence %s", evidence.id)
        findings["audio_track"] = None
        findings["audio_error"] = "The sound could not be analyzed."
    return findings


class Crashed(Exception):
    """This file took the whole server down before."""


def _analyze_once(evidence: Evidence) -> dict:
    path = evidence_path(evidence)
    if not path.is_file():
        raise FileNotFoundError(path)
    # One byte for each try. It outlives a crash of the decoder or the GPU driver, which no exception handler sees.
    marker = path.with_suffix(".tries")
    if marker.is_file() and marker.stat().st_size >= MAX_CRASHES:
        raise Crashed  # the marker stays, so that no later run brings the server down again
    with open(marker, "ab") as f:
        f.write(b".")
    try:
        return analyze(evidence)
    finally:
        marker.unlink(missing_ok=True)


def _reason(exc: Exception) -> str:
    if isinstance(exc, FileNotFoundError):
        return "The stored file is missing, so it could not be analyzed."
    if isinstance(exc, Crashed):
        return f"The server stopped {MAX_CRASHES} times while analyzing this file, so it is left out. Upload it again to try once more."
    return f"Analysis failed ({type(exc).__name__}). See the server log."


def run(investigation_id: str):
    try:
        _run(investigation_id)
    except Exception:
        log.exception("Media analysis of investigation %s failed", investigation_id)
        with SessionLocal() as db:  # otherwise it would look busy forever
            db.get(Investigation, investigation_id).status = "failed"
            db.commit()


def _run(investigation_id: str):
    with SessionLocal() as db:
        investigation = db.get(Investigation, investigation_id)
        investigation.status = "processing"
        db.commit()
        failed = False
        for evidence in investigation.evidence:
            if _stopping.is_set():
                return  # stays "processing" and continues at the next start
            if evidence.analysis:
                continue
            try:
                findings, error = _analyze_once(evidence), None
            except Exception as exc:
                log.exception("Analysis failed for evidence %s", evidence.id)
                findings, error, failed = None, _reason(exc), True
            evidence.analysis = ImageAnalysis(findings=findings, error=error)
            db.commit()
        failed = failed or any(e.analysis and e.analysis.error for e in investigation.evidence)
        investigation.status = "failed" if failed else "completed"
        db.commit()
