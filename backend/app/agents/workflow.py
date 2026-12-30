"""The investigation workflow: a master agent that plans, and six specialist agents, on LangGraph.

The agents are deterministic and call the existing services. No language model writes findings, so nothing can be
invented: every statement in a report comes from a stored result, and every link from a stored source.
"""

import logging
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Annotated, Literal, TypedDict

from fastapi import HTTPException
from langgraph.graph import END, START, StateGraph
from PIL import Image, ImageOps
from pydantic import BaseModel
from sqlalchemy import select

from app.cef import fusion
from app.database.models import ClaimRun, Investigation, InvestigationRun
from app.database.session import SessionLocal
from app.models.image import understanding
from app.services import analysis, provenance, report
from app.services.claims import pipeline
from app.services.uploads import evidence_path

log = logging.getLogger("uvicorn.error")

# One worker: investigations share one GPU and one set of provider limits.
_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="agents")
_stopping = threading.Event()

_lock = threading.Lock()  # guards the three below, and the check that an investigation has no other run
_active: set[str] = set()  # runs queued or running in this process
_cancelled: set[str] = set()
_current: str | None = None

MAX_ATTEMPTS = 2
RETRY_WAIT_S = 5  # doubles with every further attempt
MAX_RESTARTS = 2  # a run that keeps taking the server down is ended, not started forever
STEP_TIMEOUT_S = 900  # for all the waiting inside one attempt of one step
AGENTS = {
    "claim_verification": "Claim Verification Agent",
    "image_analysis": "Image Analysis Agent",
    "source_research": "Source Research Agent",
    "provenance": "Provenance Agent",
    "evidence_reasoning": "Evidence Reasoning Agent",
    "report_generation": "Report Generation Agent",
}


class Halted(Exception):
    pass


class Stopped(Halted):
    """The server is shutting down; the run stays 'running' and restarts on the next start."""


class Cancelled(Halted):
    """Someone cancelled the run. What the steps already stored is kept, and a new run reuses it."""


class AgentOutput(BaseModel):
    agent: str
    status: Literal["completed", "partial", "failed", "skipped"]
    summary: str
    data: dict = {}
    source_urls: list[str] = []
    retry: bool = False
    attempt: int = 1
    seconds: float = 0


class State(TypedDict):
    investigation_id: str
    run_id: str
    restarts: int
    deadline: float  # set for each attempt of a step
    plan: list[str]
    next: str
    outputs: Annotated[dict[str, dict], lambda old, new: {**old, **new}]


def _check_halt(run_id: str):
    if _stopping.is_set():
        raise Stopped
    if run_id in _cancelled:
        raise Cancelled


def _pause(run_id: str, seconds: float):
    end = time.monotonic() + seconds
    while (left := end - time.monotonic()) > 0:
        _check_halt(run_id)
        _stopping.wait(min(0.5, left))


def _wait(future: Future, state: State):
    """The result of queued work. Gives up at the step's deadline, and at once when the run is cancelled or the server stops."""
    while True:
        try:
            return future.result(max(0, min(0.5, state["deadline"] - time.monotonic())))
        except TimeoutError:
            if future.done():
                return future.result()
            _check_halt(state["run_id"])
            if time.monotonic() >= state["deadline"]:
                raise


def _latest_claim_run(db, investigation_id: str) -> ClaimRun | None:
    return db.scalar(select(ClaimRun).where(ClaimRun.investigation_id == investigation_id).order_by(ClaimRun.created_at.desc()).limit(1))


def _claims_to_match(run: ClaimRun | None) -> list[dict]:
    return [
        {"id": c.id, "text": c.text, "places": [e["text"] for e in c.entities if e["label"] in ("GPE", "LOC", "FAC")]}
        for c in (run.claims if run else []) if c.category == "verifiable"
    ]


# --- specialist agents -------------------------------------------------------------------------------------------


def claim_verification(db, investigation: Investigation, state: State) -> dict:
    run = _latest_claim_run(db, investigation.id) or pipeline.create_run(db, investigation)
    kinds = [c.category for c in run.claims]
    return {"summary": f"Found {len(kinds)} statement(s), {kinds.count('verifiable')} of them checkable.",
            "data": {"claim_run_id": run.id, "claims": [{"id": c.id, "text": c.text, "category": c.category} for c in run.claims]}}


def image_analysis(db, investigation: Investigation, state: State) -> dict:
    for e in investigation.evidence:
        if e.analysis and e.analysis.error:
            db.delete(e.analysis)
    db.commit()
    db.expire_all()
    late = ""
    if any(e.analysis is None for e in investigation.evidence):
        try:
            _wait(analysis.enqueue(investigation.id), state)
        except TimeoutError:
            late = " in time; if this happens again, restart the backend"
        db.expire_all()
    errors = [e.filename for e in investigation.evidence if not e.analysis or e.analysis.error]
    claims = _claims_to_match(_latest_claim_run(db, investigation.id))
    links, match_error = [], None
    for e in investigation.evidence if claims else []:
        if e.kind != "image":
            continue
        try:
            with Image.open(evidence_path(e)) as image:
                picture = ImageOps.exif_transpose(image).convert("RGB")
            # The media worker owns the GPU, so matching queues behind any other analysis.
            queued = analysis.submit(understanding.match, picture, [c["text"] for c in claims])
            try:
                results = _wait(queued, state)
            finally:
                queued.cancel()  # does nothing once the work has started
            links += [{"evidence_id": e.id, "claim_id": c["id"], **r} for c, r in zip(claims, results)]
        except Halted:
            raise
        except Exception as exc:
            log.exception("Image-claim matching failed for evidence %s", e.id)
            match_error = type(exc).__name__
    problems = [f"could not analyze {', '.join(errors)}{late}"] * bool(errors) + [f"image-claim matching failed ({match_error})"] * bool(match_error)
    return {
        "status": "partial" if problems else "completed", "retry": bool(problems),
        "summary": f"Analyzed {len(investigation.evidence) - len(errors)} of {len(investigation.evidence)} file(s) and made {len(links)} image-claim comparison(s)."
        + (f" Problems: {'; '.join(problems)}." if problems else ""),
        "data": {"links": links},
    }


def source_research(db, investigation: Investigation, state: State) -> dict:
    run = _latest_claim_run(db, investigation.id)
    researched = any(c.selected for c in run.claims)
    started = run.status == "extracted" or (run.status == "failed" and researched)
    if started:
        pipeline.start_research(db, run, None, retry=run.status == "failed")
    # Complete research is reused, so running an investigation again costs no provider calls.
    late = ""
    try:
        _wait(pipeline.queue_end(), state)
    except TimeoutError:
        late = " Research had not finished in time, so its remaining results are not in this report."
    except Cancelled:
        if started:
            pipeline.cancel(run.id)
        raise
    db.expire_all()
    beyond = sum(c.category == "verifiable" and not c.selected for c in run.claims)
    outcomes = [c.assessment.outcome for c in run.claims if c.selected and c.assessment]
    urls = sorted({e.source.url for c in run.claims for e in c.evidence if e.relation != "unrelated"})
    failed = run.status != "completed"
    return {
        "status": "partial" if failed else "completed", "retry": failed, "source_urls": urls,
        "summary": f"Researched {len(outcomes)} claim(s) and kept {len(urls)} relevant source(s)."
        + (f" {beyond} more checkable claim(s) were not researched, because of the limit for one run or your selection." if beyond else "")
        + late + (f" {run.error}" if failed and run.error else ""),
        "data": {"outcomes": {o: outcomes.count(o) for o in sorted(set(outcomes))}},
    }


def provenance_agent(db, investigation: Investigation, state: State) -> dict:
    claims = _claims_to_match(_latest_claim_run(db, investigation.id))
    records, unread = [], []
    for e in investigation.evidence:
        _check_halt(state["run_id"])
        try:
            if time.monotonic() >= state["deadline"]:
                raise TimeoutError
            records.append(provenance.inspect(db, e, claims))
        except Exception:
            log.exception("Reading origin data failed for evidence %s", e.id)
            unread.append(e.filename)
    leads = sum(c[k]["status"] == "possible_mismatch" for r in records for c in r["claim_checks"] for k in ("date", "place"))
    return {
        "status": "completed" if not unread else "partial" if records else "failed", "retry": bool(unread),
        "summary": f"Read origin data for {len(records)} file(s); {leads} possible date or place mismatch(es)."
        + (f" Problems: could not read {', '.join(unread)}." if unread else ""), "data": {"records": records},
    }


def evidence_reasoning(db, investigation: Investigation, state: State) -> dict:
    run = _latest_claim_run(db, investigation.id)
    links = state["outputs"].get("image_analysis", {}).get("data", {}).get("links", [])
    records = state["outputs"].get("provenance", {}).get("data", {}).get("records", [])
    fused = fusion.fuse([report.claim_input(c) for c in run.claims] if run else [], [report.media_input(e) for e in investigation.evidence], links, records)
    title, level = fused["assessment"]["title"], fused["assessment"]["support_level"]
    return {"summary": f"{title}." if level == "none" else f"{title} ({level} support).", "data": fused}


def report_generation(db, investigation: Investigation, state: State) -> dict:
    built = report.build(investigation, _latest_claim_run(db, investigation.id), state["outputs"])
    return {"summary": f"Report ready with {len(built['sources'])} source(s).", "data": built, "source_urls": [s["url"] for s in built["sources"]]}


FUNCTIONS = {
    "claim_verification": claim_verification, "image_analysis": image_analysis, "source_research": source_research,
    "provenance": provenance_agent, "evidence_reasoning": evidence_reasoning, "report_generation": report_generation,
}

# --- coordination ------------------------------------------------------------------------------------------------


def _plan(db, investigation: Investigation) -> dict[str, str | None]:
    """Agent -> None to run it, or the reason to skip it."""
    no_claim = None if investigation.claim else "No claim was given."
    no_media = None if investigation.evidence else "No file was given."
    return {"claim_verification": no_claim, "image_analysis": no_media, "source_research": no_claim,
            "provenance": no_media, "evidence_reasoning": None, "report_generation": None}


def _save_trace(run_id: str, outputs: dict, current: str | None = None, restarts: int = 0):
    with SessionLocal() as db:
        steps = [{k: v for k, v in o.items() if k not in ("data", "retry")} | {"key": key} for key, o in sorted(outputs.items(), key=lambda o: list(AGENTS).index(o[0]))]
        if current:
            steps.append({"key": current, "agent": AGENTS[current], "status": "running", "restarts": restarts,
                          "summary": f"Started again because the server stopped ({restarts} of {MAX_RESTARTS})." if restarts else ""})
        db.get(InvestigationRun, run_id).trace = steps
        db.commit()


def master(state: State) -> dict:
    """Plan once, then choose the next agent: retry a failed one within the limit, otherwise move on."""
    _check_halt(state["run_id"])
    outputs, new = state["outputs"], {}
    if not state["plan"]:
        with SessionLocal() as db:
            plan = _plan(db, db.get(Investigation, state["investigation_id"]))
        new = {k: AgentOutput(agent=AGENTS[k], status="skipped", summary=why).model_dump() for k, why in plan.items() if why}
        outputs = {**outputs, **new}
        state = {**state, "plan": list(plan)}
    step = "end"
    for name in state["plan"]:
        done = outputs.get(name)
        nothing_to_research = name == "source_research" and not any(
            c["category"] == "verifiable" for c in outputs.get("claim_verification", {}).get("data", {}).get("claims", []))
        if done is None and nothing_to_research:
            new[name] = AgentOutput(agent=AGENTS[name], status="skipped", summary=(
                "The claims could not be read, so nothing was researched." if outputs.get("claim_verification", {}).get("status") == "failed"
                else "There is no checkable claim to research.")).model_dump()
            outputs = {**outputs, name: new[name]}
        elif done is None or (done["retry"] and done["attempt"] < MAX_ATTEMPTS):
            step = name
            break
    _save_trace(state["run_id"], outputs, step if step != "end" else None, state["restarts"])
    return {"plan": state["plan"], "next": step, "outputs": new}


def _node(name: str):
    def run(state: State) -> dict:
        earlier = state["outputs"].get(name, {})
        attempt = earlier.get("attempt", 0) + 1
        if attempt > 1:
            _pause(state["run_id"], RETRY_WAIT_S * 2 ** (attempt - 2))
        state = {**state, "deadline": time.monotonic() + STEP_TIMEOUT_S}
        started = time.perf_counter()
        try:
            with SessionLocal() as db:
                result = {"status": "completed", **FUNCTIONS[name](db, db.get(Investigation, state["investigation_id"]), state)}
        except HTTPException as exc:  # the services' own refusals, for example no provider configured; retrying cannot help
            result = {"status": "failed", "summary": str(exc.detail)}
        except Halted:
            raise
        except Exception as exc:
            if _stopping.is_set():
                raise Stopped from exc
            log.exception("%s failed", AGENTS[name])
            result = {"status": "failed", "summary": f"This step failed ({type(exc).__name__}). See the server log.", "retry": True}
        if result["status"] == "failed" and earlier.get("status") == "partial":
            # What the first attempt found is still valid.
            result = {**{k: earlier[k] for k in ("status", "data", "source_urls", "retry")},
                      "summary": f"{earlier['summary']} Another attempt failed, so this first result was kept."}
        output = AgentOutput(agent=AGENTS[name], attempt=attempt, seconds=round(time.perf_counter() - started, 2), **result)
        return {"outputs": {name: output.model_dump()}}

    return run


def _build():
    graph = StateGraph(State)
    graph.add_node("master", master)
    graph.add_edge(START, "master")
    for name in FUNCTIONS:
        graph.add_node(name, _node(name))
        graph.add_edge(name, "master")
    graph.add_conditional_edges("master", lambda s: s["next"], {**{n: n for n in FUNCTIONS}, "end": END})
    return graph.compile()


_graph = _build()


def start(db, investigation: Investigation) -> InvestigationRun:
    with _lock:  # two clicks at the same moment must not start two runs
        run = db.scalar(select(InvestigationRun).where(InvestigationRun.investigation_id == investigation.id, InvestigationRun.status == "running"))
        if run and run.id in _active:
            raise HTTPException(409, "This investigation is already running")
        if not run:
            run = InvestigationRun(investigation_id=investigation.id)
            db.add(run)
            db.commit()
        # Otherwise nothing is working on that run any more, so it is taken up again.
        _enqueue(run.id)
    return run


def _enqueue(run_id: str):
    if run_id not in _active:
        _active.add(run_id)
        _worker.submit(execute, run_id)


def cancel(db, run: InvestigationRun):
    """Stop at the next safe point. A run that is only waiting, or that nothing is working on, ends at once."""
    with _lock:
        db.refresh(run)
        if run.status != "running":
            raise HTTPException(409, "This run has already ended")
        if run.id == _current:
            _cancelled.add(run.id)
        else:
            _finish(run.id, "cancelled", note="Cancelled before it started.")
    db.refresh(run)


def _finish(run_id: str, status: str, report: dict | None = None, note: str = ""):
    """Store how the run ended. Tried again if the database is busy, because a lost ending looks like a run that never stops."""
    for wait in (1, 5, None):
        try:
            with SessionLocal() as db:
                run = db.get(InvestigationRun, run_id)
                run.trace = [{**s, "status": "skipped" if status == "cancelled" else "failed", "summary": note} if s["status"] == "running" else s for s in run.trace]
                run.report, run.status, run.finished_at = report, status, datetime.now(timezone.utc)
                db.commit()
            return
        except Exception:
            log.exception("The end of run %s could not be stored", run_id)
            if wait:
                time.sleep(wait)


def execute(run_id: str):
    global _current
    with _lock:
        _current = run_id
    try:
        _execute(run_id)
    except Exception:  # the row stays "running": the next start of the server, or of this investigation, takes it up again
        log.exception("Investigation run %s could not be carried out", run_id)
    finally:
        with _lock:
            _current = None
            _active.discard(run_id)
            _cancelled.discard(run_id)


def _execute(run_id: str):
    with SessionLocal() as db:
        run = db.get(InvestigationRun, run_id)
        if run.status != "running":  # cancelled while it waited
            return
        investigation_id = run.investigation_id
        # A trace at this point means that the server went down during an earlier try.
        restarts = max((s.get("restarts", 0) for s in run.trace), default=0) + 1 if run.trace else 0
    if restarts > MAX_RESTARTS:
        return _finish(run_id, "failed", note=f"The server stopped {restarts} times during this step, so the run was ended. Finished work is kept.")
    try:
        # Each agent takes two graph steps (itself and the master), at most MAX_ATTEMPTS times.
        final = _graph.invoke(
            {"investigation_id": investigation_id, "run_id": run_id, "restarts": restarts, "deadline": 0, "plan": [], "next": "", "outputs": {}},
            {"recursion_limit": 2 * MAX_ATTEMPTS * len(FUNCTIONS) + 3},
        )["outputs"]
    except Stopped:
        with SessionLocal() as db:
            db.get(InvestigationRun, run_id).trace = []  # an orderly stop is not the run's fault
            db.commit()
        return
    except Cancelled:
        return _finish(run_id, "cancelled", note="Cancelled. Finished work is kept, and a new run will reuse it.")
    except Exception:
        log.exception("Investigation run %s failed", run_id)
        return _finish(run_id, "failed", note="This step ended unexpectedly. See the server log.")
    made = final.get("report_generation", {})
    built = made["data"] if made.get("status") == "completed" else None
    clean = all(o["status"] in ("completed", "skipped") for o in final.values())
    _finish(run_id, "failed" if built is None else "completed" if clean else "partial", built)


def resume_unfinished():
    _stopping.clear()
    with SessionLocal() as db:
        ids = db.scalars(select(InvestigationRun.id).where(InvestigationRun.status == "running").order_by(InvestigationRun.created_at)).all()
    with _lock:
        for run_id in ids:
            _enqueue(run_id)


def request_stop():
    _stopping.set()


def shutdown():
    _worker.shutdown(wait=True, cancel_futures=True)
