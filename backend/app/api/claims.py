from collections import Counter

from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import ensure_room
from app.database.models import Claim, ClaimRun, Investigation
from app.database.session import get_db
from app.schemas.claims import (
    ClaimEvidenceOut, ClaimReportOut, ClaimRunOut, ClaimRunSummaryOut, ClaimTextIn, ResearchIn, RunAssessmentOut,
    RunEvidenceOut,
)
from app.services.claims import pipeline

router = APIRouter(prefix="/api", tags=["claims"])


def _run(db: Session, run_id: str) -> ClaimRun:
    run = db.get(ClaimRun, run_id)
    if not run:
        raise HTTPException(404, "Claim run not found")
    return run


@router.post("/claims", response_model=ClaimRunOut, status_code=201)
def submit_claim(body: ClaimTextIn, db: Session = Depends(get_db)):
    """Create a claim investigation, then extract and classify its statements."""
    investigation = Investigation(claim=body.text)
    db.add(investigation)
    db.flush()
    return pipeline.create_run(db, investigation)


@router.post("/investigations/{investigation_id}/claim-runs", response_model=ClaimRunOut, status_code=201)
def extract_claims(investigation_id: str, db: Session = Depends(get_db)):
    """Extract and classify the claim text of an existing investigation."""
    investigation = db.get(Investigation, investigation_id)
    if not investigation:
        raise HTTPException(404, "Investigation not found")
    return pipeline.create_run(db, investigation)


@router.post("/claim-runs/{run_id}/research", response_model=ClaimRunOut, status_code=202)
def start_research(run_id: str, body: ResearchIn | None = Body(None), db: Session = Depends(get_db)):
    ensure_room(db, ClaimRun.id, ClaimRun.status == "researching")
    return pipeline.start_research(db, _run(db, run_id), body.claim_ids if body else None)


@router.post("/claim-runs/{run_id}/retry", response_model=ClaimRunOut, status_code=202)
def retry_research(run_id: str, db: Session = Depends(get_db)):
    """Research again only the claims whose research failed or did not finish."""
    ensure_room(db, ClaimRun.id, ClaimRun.status == "researching")
    return pipeline.start_research(db, _run(db, run_id), None, retry=True)


@router.get("/claim-runs", response_model=list[ClaimRunSummaryOut])
def list_runs(investigation_id: str | None = None, db: Session = Depends(get_db)):
    # shortcut: newest 200 only, add paging when history outgrows it
    query = select(ClaimRun).order_by(ClaimRun.created_at.desc()).limit(200)
    if investigation_id:
        query = query.where(ClaimRun.investigation_id == investigation_id)
    return [
        ClaimRunSummaryOut(
            id=r.id, investigation_id=r.investigation_id, status=r.status, created_at=r.created_at, finished_at=r.finished_at,
            original_text=r.original_text[:300], claims=len(r.claims),
            verifiable=sum(c.category == "verifiable" for c in r.claims),
            outcomes=Counter(c.assessment.outcome for c in r.claims if c.assessment and c.assessment.research_complete),
            incomplete=sum(bool(c.assessment and not c.assessment.research_complete) for c in r.claims),
        )
        for r in db.scalars(query)
    ]


@router.get("/claim-runs/{run_id}", response_model=ClaimRunOut)
def get_run(run_id: str, db: Session = Depends(get_db)):
    return _run(db, run_id)


def _evidence(claim: Claim) -> dict:
    by = lambda relation: [e for e in claim.evidence if e.relation == relation]  # noqa: E731
    return {
        "claim_id": claim.id, "text": claim.text, "category": claim.category,
        "supporting": by("supports"), "contradicting": by("contradicts"),
        "contextual": by("context"), "unrelated": by("unrelated"),
    }


@router.get("/claim-runs/{run_id}/evidence", response_model=RunEvidenceOut)
def get_evidence(run_id: str, db: Session = Depends(get_db)):
    run = _run(db, run_id)
    return RunEvidenceOut(run_id=run.id, status=run.status, claims=[ClaimEvidenceOut(**_evidence(c)) for c in run.claims])


@router.get("/claim-runs/{run_id}/assessment", response_model=RunAssessmentOut)
def get_assessment(run_id: str, db: Session = Depends(get_db)):
    run = _run(db, run_id)
    reports = []
    for c in run.claims:
        used = {e.source.id: e.source for e in c.evidence if e.relation != "unrelated"}
        reports.append(ClaimReportOut(
            **_evidence(c), run_id=run.id, investigation_id=run.investigation_id, original_text=run.original_text,
            span=(c.start, c.end), entities=c.entities, specific=c.specific, source_references=list(used.values()),
            assessment=c.assessment, unresolved_questions=c.assessment.unresolved_questions if c.assessment else [],
        ))
    return RunAssessmentOut(
        run_id=run.id, investigation_id=run.investigation_id, status=run.status,
        research_complete=run.status == "completed", claims=reports,
    )
