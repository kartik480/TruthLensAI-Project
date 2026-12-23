import hashlib
import io
import logging
from concurrent.futures import ThreadPoolExecutor

from PIL import Image, ImageOps
from sqlalchemy import select

from app.database.models import Evidence, ImageAnalysis, Investigation
from app.database.session import SessionLocal
from app.models.image import detector, forensics
from app.services.uploads import evidence_path

log = logging.getLogger("uvicorn.error")

# One worker: the GPU has 4 GB, so images are analyzed strictly one after another.
_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="analysis")


def enqueue(investigation_id: str):
    return _worker.submit(run, investigation_id)


def resume_unfinished():
    """Queue image investigations that a restart interrupted or that predate image analysis."""
    with SessionLocal() as db:
        ids = db.scalars(
            select(Investigation.id)
            .where(Investigation.status.in_(("pending", "processing")))
            .where(Investigation.evidence.any(Evidence.kind == "image"))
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


def run(investigation_id: str):
    with SessionLocal() as db:
        investigation = db.get(Investigation, investigation_id)
        investigation.status = "processing"
        db.commit()
        failed = False
        for evidence in investigation.evidence:
            if evidence.kind != "image" or evidence.analysis:
                continue
            try:
                findings, error = analyze_image(evidence), None
            except Exception as exc:
                log.exception("Image analysis failed for evidence %s", evidence.id)
                findings, error, failed = None, f"Analysis failed ({type(exc).__name__}). See the server log.", True
            evidence.analysis = ImageAnalysis(findings=findings, error=error)
            db.commit()
        failed = failed or any(e.analysis and e.analysis.error for e in investigation.evidence)
        investigation.status = "failed" if failed else "completed"
        db.commit()
