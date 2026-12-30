import tempfile
import threading
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import HTMLResponse
from PIL import Image, ImageOps
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents import workflow
from app.core.config import settings
from app.core.security import ensure_room
from app.database.models import Investigation, InvestigationRun
from app.database.session import get_db
from app.models.audio import speech
from app.models.image import understanding
from app.models.video import frames
from app.schemas.runs import ImageClaimOut, RunOut, RunSummaryOut
from app.services import analysis, provenance, report
from app.services.uploads import save_upload

router = APIRouter(prefix="/api", tags=["investigation runs"])
_comparisons = threading.BoundedSemaphore(4)  # each holds a decoded picture, up to 150 MB, while it waits


def _run(db: Session, run_id: str) -> InvestigationRun:
    run = db.get(InvestigationRun, run_id)
    if not run:
        raise HTTPException(404, "Run not found")
    return run


@router.post("/investigations/{investigation_id}/runs", response_model=RunOut, status_code=202)
def start_run(investigation_id: str, db: Session = Depends(get_db)):
    """Start the agent workflow. Poll the run for progress."""
    investigation = db.get(Investigation, investigation_id)
    if not investigation:
        raise HTTPException(404, "Investigation not found")
    ensure_room(db, InvestigationRun.id, InvestigationRun.status == "running")
    return workflow.start(db, investigation)


@router.post("/runs/{run_id}/cancel", response_model=RunOut, status_code=202)
def cancel_run(run_id: str, db: Session = Depends(get_db)):
    """Stop a run at the next safe point. Finished work is kept."""
    run = _run(db, run_id)
    workflow.cancel(db, run)
    return run


@router.get("/runs", response_model=list[RunSummaryOut])
def list_runs(investigation_id: str | None = None, db: Session = Depends(get_db)):
    # shortcut: newest 200 only, add paging when history outgrows it
    query = select(InvestigationRun).order_by(InvestigationRun.created_at.desc()).limit(200)
    if investigation_id:
        query = query.where(InvestigationRun.investigation_id == investigation_id)
    titles = lambda i: i.claim or ", ".join(e.filename for e in i.evidence)  # noqa: E731
    return [
        RunSummaryOut(id=r.id, investigation_id=r.investigation_id, status=r.status, created_at=r.created_at, finished_at=r.finished_at,
                      title=titles(db.get(Investigation, r.investigation_id))[:200],
                      assessment=r.report["fusion"]["assessment"]["title"] if r.report else None,
                      unfinished=[s["agent"] for s in r.trace if s["status"] in ("partial", "failed")],
                      claims=len(r.report["claims"]) if r.report else None, sources=len(r.report["sources"]) if r.report else None,
                      passages=sum(len(s["relations"]) for s in r.report["sources"]) if r.report else None)
        for r in db.scalars(query)
    ]


@router.get("/runs/{run_id}", response_model=RunOut)
def get_run(run_id: str, db: Session = Depends(get_db)):
    return _run(db, run_id)


@router.get("/runs/{run_id}/report.html")
def download_report(run_id: str, db: Session = Depends(get_db)):
    run = _run(db, run_id)
    if not run.report:
        raise HTTPException(409, "This run has no report yet")
    opened = db.get(Investigation, run.investigation_id).created_at
    record = {"status": run.status, "opened": opened, "started": run.created_at, "finished": run.finished_at}
    return HTMLResponse(report.to_html(run.report, record), headers={
        "Content-Disposition": f'attachment; filename="truthlens-report-{run.id[:8]}.html"', "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'",
    })


@router.post("/image-claim", response_model=ImageClaimOut)
def compare_image_and_claim(claim: str = Form(min_length=1, max_length=1000), file: UploadFile = File(), db: Session = Depends(get_db)):
    """Compare one image with one claim. Nothing is stored, and AI generation is not checked."""
    if not claim.strip():
        raise HTTPException(422, "Enter a claim")
    if not _comparisons.acquire(blocking=False):
        raise HTTPException(429, "Too many comparisons are running. Try again shortly", {"Retry-After": "10"})
    try:
        return _compare(claim, file)
    finally:
        _comparisons.release()


def _compare(claim: str, file: UploadFile) -> ImageClaimOut:
    with tempfile.TemporaryDirectory() as folder:
        evidence = save_upload(file, Path(folder))
        if evidence.kind != "image":
            raise HTTPException(415, "Only images can be compared with a claim")
        with Image.open(Path(folder) / f"{evidence.id}.{evidence.format}") as image:
            picture = ImageOps.exif_transpose(image).convert("RGB")
            taken = image.getexif().get_ifd(0x8769).get(36867)
    [result] = analysis.call(understanding.match, picture, [claim.strip()], timeout=workflow.STEP_TIMEOUT_S)
    return ImageClaimOut(
        **result, date=provenance.check_date(claim, str(taken) if taken else None),
        subject_mismatch={"related": "no", "unrelated": "possible", "unclear": "unclear"}[result["relation"]],
        limitations=understanding.CARD["limitations"],
    )


@router.get("/models/image-claim", tags=["models"])
def image_claim_model():
    return understanding.CARD


@router.get("/models/video", tags=["models"])
def video_model():
    return frames.CARD


@router.get("/models/audio", tags=["models"])
def audio_model():
    return speech.CARD
