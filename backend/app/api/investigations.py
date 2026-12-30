import shutil
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import ensure_room
from app.database.models import Evidence, ImageAnalysis, Investigation
from app.database.session import get_db
from app.schemas.investigation import InvestigationDetailOut, InvestigationOut, StatsOut
from app.services import analysis
from app.services.uploads import evidence_path, save_upload

router = APIRouter(prefix="/api", tags=["investigations"])


@router.post("/investigations", response_model=InvestigationOut, status_code=201)
def create_investigation(
    claim: str = Form("", max_length=settings.max_claim_chars),
    files: list[UploadFile] = File([]),
    db: Session = Depends(get_db),
):
    claim = claim.strip()
    if not claim and not files:
        raise HTTPException(422, "Provide a claim or at least one file")
    if len(files) > settings.max_files:
        raise HTTPException(422, f"At most {settings.max_files} files per investigation")
    if files:
        ensure_room(db, Investigation.id, Investigation.status.in_(("pending", "processing")), Investigation.evidence.any())
        if shutil.disk_usage(settings.storage_dir).free < settings.min_free_disk_mb * 1024 * 1024:
            raise HTTPException(507, "The server is low on disk space, so it cannot take files now")

    investigation = Investigation(id=uuid4().hex, claim=claim or None)
    folder = settings.storage_dir / "uploads" / investigation.id
    folder.mkdir(parents=True)
    try:
        investigation.evidence = [save_upload(f, folder) for f in files]
        db.add(investigation)
        db.commit()
    except Exception:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    db.refresh(investigation)  # read the status before a worker can change it
    if investigation.evidence:
        analysis.enqueue(investigation.id)
    return investigation


@router.get("/investigations", response_model=list[InvestigationOut])
def list_investigations(db: Session = Depends(get_db)):
    # shortcut: newest 200 only, add paging when history outgrows it
    return db.scalars(select(Investigation).order_by(Investigation.created_at.desc()).limit(200)).all()


@router.get("/investigations/{investigation_id}", response_model=InvestigationDetailOut)
def get_investigation(investigation_id: str, db: Session = Depends(get_db)):
    investigation = db.get(Investigation, investigation_id)
    if not investigation:
        raise HTTPException(404, "Investigation not found")
    return investigation


@router.get("/evidence/{evidence_id}/image")
def get_evidence_image(evidence_id: str, db: Session = Depends(get_db)):
    evidence = db.get(Evidence, evidence_id)
    if not evidence or evidence.kind != "image" or not evidence_path(evidence).is_file():
        raise HTTPException(404, "Image not found")
    media_type = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp"}[evidence.format]
    return FileResponse(evidence_path(evidence), media_type=media_type, headers={"X-Content-Type-Options": "nosniff"})


PLAYABLE = {
    "mp4": "video/mp4", "mov": "video/quicktime", "webm": "video/webm", "avi": "video/x-msvideo",
    "wav": "audio/wav", "mp3": "audio/mpeg", "m4a": "audio/mp4", "flac": "audio/flac", "ogg": "audio/ogg",
}


@router.get("/evidence/{evidence_id}/media")
def get_evidence_media(evidence_id: str, db: Session = Depends(get_db)):
    """The uploaded video or recording, for the player on the page."""
    evidence = db.get(Evidence, evidence_id)
    if not evidence or evidence.kind == "image" or not evidence_path(evidence).is_file():
        raise HTTPException(404, "File not found")
    return FileResponse(evidence_path(evidence), media_type=PLAYABLE[evidence.format], headers={"X-Content-Type-Options": "nosniff"})


@router.get("/evidence/{evidence_id}/frames/{index}")
def get_evidence_frame(evidence_id: str, index: int, db: Session = Depends(get_db)):
    evidence = db.get(Evidence, evidence_id)
    path = analysis.frames_dir(evidence) / f"{index}.jpg" if evidence and evidence.kind == "video" else None
    if not path or not path.is_file():
        raise HTTPException(404, "Frame not found")
    return FileResponse(path, media_type="image/jpeg", headers={"X-Content-Type-Options": "nosniff"})


@router.get("/stats", response_model=StatsOut)
def stats(db: Session = Depends(get_db)):
    by_status = dict(
        db.execute(select(Investigation.overall_status, func.count()).group_by(Investigation.overall_status)).all()
    )
    by_kind = dict(db.execute(select(Evidence.kind, func.count()).group_by(Evidence.kind)).all())
    return StatsOut(
        total=sum(by_status.values()),
        pending=by_status.get("pending", 0),
        processing=by_status.get("processing", 0),
        completed=by_status.get("completed", 0),
        partial=by_status.get("partial", 0),
        failed=by_status.get("failed", 0),
        cancelled=by_status.get("cancelled", 0),
        images_flagged=db.scalar(
            select(func.count()).where(
                ImageAnalysis.findings["detector"]["verdict"].as_string() == "likely_ai"
            )
        ),
        evidence_by_kind={kind: by_kind.get(kind, 0) for kind in ("image", "video", "audio")},
    )
