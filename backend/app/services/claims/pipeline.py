"""Claim pipeline: extraction runs in the request (spaCy, under a second); research runs on one background worker.

Retrieval (research.py), source assessment (sources.py), stance (NLI model) and reasoning (reason.py) are
separate steps. The outcome is computed only from evidence rows that were stored for the claim.
"""

import logging
import re
import threading
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import select

from app.core.config import settings
from app.database.models import Claim, ClaimAssessment, ClaimEvidence, ClaimRun, ClaimSource, Investigation
from app.database.session import SessionLocal
from app.models.text import nlp
from app.services.claims import extract, reason, research, sources

log = logging.getLogger("uvicorn.error")

# One worker, so runs never compete for the CPU models or hit provider rate limits in parallel.
_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="claims")
_stopping = threading.Event()
_starting = threading.Lock()  # two requests at the same moment must not start the same research twice
_cancelled: set[str] = set()

STANCE_THRESHOLD = 0.7  # uncalibrated; see reason.py limitations
RELEVANCE_THRESHOLD = 0.35
DUPLICATE_THRESHOLD = 0.9
PASSAGES_PER_SOURCE = 2
PREFILTER = 8
PARTIAL_RATING = re.compile(r"\b(part(ly|ially)?|half|mixture|mixed|misleading|missing context|but|not (false|fake|incorrect|wrong))\b", re.I)
FALSE_RATING = re.compile(r"\b(false|fake|incorrect|pants on fire|hoax|fabricated|(not|isn['\u2019]t) (true|right|correct|accurate)|wrong)\b", re.I)
TRUE_RATING = re.compile(r"^\s*(true|correct|accurate|mostly true|mostly correct)\b", re.I)
WIRE = re.compile(r"\((Reuters|AP|AFP)\)")  # agency dateline: the text is that agency's report
WIRE_DOMAINS = {"reuters.com": {"Reuters"}, "apnews.com": {"AP"}, "afp.com": {"AFP"}}
# A page debunking a claim quotes it, and the quote alone reads as support.
QUOTED = re.compile(r"^\s*>|\b(myths?|hoax(es)?|rumou?rs?|debunk\w*|misinformation|conspiracy|false(ly)? claim\w*)\b", re.I | re.M)
# A run fails when a provider does not answer, but what the others found is kept, so people see "partial".
INVESTIGATION_STATUS = {"extracted": "pending", "researching": "processing", "completed": "completed", "failed": "partial"}


def _now():
    return datetime.now(timezone.utc)


def _sync_status(investigation: Investigation, run: ClaimRun):
    # Investigations with files keep the media workflow's status; claim progress is shown on the run.
    if not investigation.evidence:
        investigation.status = INVESTIGATION_STATUS[run.status]


def _claim_dict(claim: Claim) -> dict:
    return {"text": claim.text, "category": claim.category, "reasons": claim.reasons, "entities": claim.entities}


def create_run(db, investigation: Investigation) -> ClaimRun:
    if not investigation.claim:
        raise HTTPException(422, "This investigation has no claim text")
    if db.scalar(select(ClaimRun.id).where(ClaimRun.investigation_id == investigation.id, ClaimRun.status == "researching")):
        raise HTTPException(409, "Claim research is already running for this investigation")
    run = ClaimRun(investigation_id=investigation.id, investigation=investigation, config={
        "extraction": nlp.CARD["sentences_and_entities"], "rules_version": reason.RULES_VERSION,
    })
    run.claims = [Claim(**c) for c in extract.extract(investigation.claim)]
    for claim in run.claims:
        if claim.category != "verifiable":
            claim.assessment = ClaimAssessment(**reason.assess(_claim_dict(claim), [], {}))
    if not any(c.category == "verifiable" for c in run.claims):
        run.status, run.finished_at = "completed", _now()
    else:
        run.status = "extracted"
    db.add(run)
    _sync_status(investigation, run)
    db.commit()
    return run


def _incomplete(claim: Claim) -> bool:
    return claim.selected and not (claim.assessment and claim.assessment.research_complete)


def start_research(db, run: ClaimRun, claim_ids: list[str] | None, retry: bool = False) -> ClaimRun:
    """retry: research again only the selected claims whose research failed or never finished.

    Claims with complete research keep their evidence; retried claims have theirs replaced, never appended.
    """
    with _starting:
        db.refresh(run)
        return _start_research(db, run, claim_ids, retry)


def _start_research(db, run: ClaimRun, claim_ids: list[str] | None, retry: bool) -> ClaimRun:
    if run.status == "researching":
        raise HTTPException(409, "Research is already running")
    verifiable = [c for c in run.claims if c.category == "verifiable"]
    if retry:
        chosen = [c for c in verifiable if _incomplete(c)]
        if not chosen:
            raise HTTPException(422, "Nothing to retry: research is complete for every researched claim")
    elif claim_ids is None:
        chosen = verifiable[: settings.max_research_claims]
    else:
        wanted = set(claim_ids)
        chosen = [c for c in verifiable if c.id in wanted]
        if len(chosen) != len(wanted):
            raise HTTPException(422, "Only verifiable claims from this run can be researched")
        if len(chosen) > settings.max_research_claims:
            raise HTTPException(422, f"At most {settings.max_research_claims} claims per research run")
    if not chosen:
        raise HTTPException(422, "There are no verifiable claims to research")
    providers = research.provider_config()
    if "enabled" not in providers.values():
        raise HTTPException(
            503,
            "No research provider is available. Set TRUTHLENS_TAVILY_API_KEY or TRUTHLENS_GOOGLE_FACTCHECK_API_KEY, "
            "or include wikipedia in TRUTHLENS_RESEARCH_PROVIDERS.",
        )
    if not retry:
        for claim in run.claims:
            claim.selected = claim in chosen
    run.status, run.error, run.finished_at = "researching", None, None
    run.config = {
        **run.config, "retry": retry, "providers": providers, "models": nlp.CARD, "source_tiers": sources.TIERS["version"],
        "thresholds": {"stance": STANCE_THRESHOLD, "relevance": RELEVANCE_THRESHOLD, "duplicate": DUPLICATE_THRESHOLD},
    }
    _sync_status(run.investigation, run)
    db.commit()
    _cancelled.discard(run.id)  # a cancel that came too late for earlier research is not meant for this one
    enqueue(run.id)
    return run


def enqueue(run_id: str, resume: bool = False):
    return _worker.submit(run_research, run_id, resume)


def cancel(run_id: str):
    """Stop after the claim that is being researched. The rest stays incomplete and can be retried."""
    _cancelled.add(run_id)


def resume_unfinished():
    """Continue research that a shutdown interrupted. Claims already completed are kept."""
    _stopping.clear()
    with SessionLocal() as db:
        ids = db.scalars(select(ClaimRun.id).where(ClaimRun.status == "researching").order_by(ClaimRun.created_at)).all()
    for run_id in ids:
        enqueue(run_id, resume=True)


def queue_end():
    """Done when everything queued so far has finished; the worker is single-threaded."""
    return _worker.submit(lambda: None)


def wait(timeout: float):
    queue_end().result(timeout)


def request_stop():
    _stopping.set()


def shutdown():
    _worker.shutdown(wait=True, cancel_futures=True)


def _content_words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) > 3 or w.isdigit()}


def _relation(hit: research.Hit, relevance: float, scores: dict | None, passage: str = "") -> str:
    if relevance < RELEVANCE_THRESHOLD or scores is None:
        return "unrelated"
    if hit.source_type == "fact_check":
        # Similar wording is not enough: "Sydney is the capital" rated false says nothing against "Canberra is".
        # A false review refutes this claim only if this claim implies it; a true one supports only if it implies this claim.
        rating = hit.rating or ""
        if PARTIAL_RATING.search(rating):
            return "context"
        if FALSE_RATING.search(rating) and scores.get("claim_entails_review", 0) >= STANCE_THRESHOLD:
            return "contradicts"
        if TRUE_RATING.match(rating) and scores.get("entailment", 0) >= STANCE_THRESHOLD:
            return "supports"
        # A rating written as a sentence can only refute: "This isn't right. The government is abolishing NHS England"
        # reads as support for the claim it rejects.
        if not TRUE_RATING.match(rating) and min(scores.get("rating_contradicts", 0), scores.get("claim_entails_review", 0)) >= STANCE_THRESHOLD:
            return "contradicts"
        return "context"
    if scores.get("entailment", 0) >= STANCE_THRESHOLD:
        # Fact-checkers support a claim only through a published rating, never through page text.
        quoted = QUOTED.search(passage) or sources.tier_of(sources.hostname(hit.url))[0] == "fact_checker"
        return "context" if quoted else "supports"
    if scores.get("contradiction", 0) >= STANCE_THRESHOLD:
        return "contradicts"
    return "context"


def _groups(rows: list[dict], vectors) -> list[str]:
    """Same publisher, same wire agency, or near-identical passages (one report repeated) share an independence group."""
    parent = list(range(len(rows)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in range(len(rows)):
        for j in range(i):
            same_domain = rows[i]["domain"] == rows[j]["domain"]
            # Syndicated copies keep the headline even when the passage text is edited.
            syndicated = len(rows[i]["headline"]) >= 20 and rows[i]["headline"] == rows[j]["headline"]
            if same_domain or syndicated or rows[i]["wire"] & rows[j]["wire"] or float(vectors[i] @ vectors[j]) >= DUPLICATE_THRESHOLD:
                parent[find(i)] = find(j)
    members = defaultdict(set)
    for i, row in enumerate(rows):
        members[find(i)].add(row["domain"])
    return [" + ".join(sorted(members[find(i)])) for i in range(len(rows))]


def _answered_before(claim: Claim, status: dict[str, str]) -> bool:
    """True when a service that answered for the stored research fails now, so replacing it would lose evidence."""
    old = claim.assessment.provider_status if claim.assessment else {}
    return any(old.get(p) in ("ok", "no_results") for p, s in status.items() if s == "timeout" or s.startswith("error"))


def research_claim(db, run: ClaimRun, claim: Claim, known: dict[str, ClaimSource]) -> bool:
    """Retrieve, assess, relate and reason for one claim. Returns False when a provider failed."""
    hits, status = research.search(_claim_dict(claim))
    if _answered_before(claim, status):
        return claim.assessment.research_complete
    # One page can review several claims, each with its own rating, so reviews merge only with the same review.
    merged: dict[tuple[str, str | None], research.Hit] = {}
    for hit in hits:
        key = (sources.normalize_url(hit.url), hit.reviewed_claim)
        if key in merged:
            merged[key].queries += hit.queries
            merged[key].passages += [p for p in hit.passages if p not in merged[key].passages]
        else:
            merged[key] = hit
    words = _content_words(claim.text)
    candidates = [
        (key, hit, p) for key, hit in merged.items()
        # Long articles give hundreds of passages; embed only those sharing the most words with the claim.
        for p in sorted(dict.fromkeys(p for p in hit.passages if p.strip()), key=lambda p: -len(words & _content_words(p)))[:PREFILTER]
    ]

    rows = []
    if candidates:
        vectors = nlp.embed([claim.text] + [p for _, _, p in candidates])
        relevance = vectors[1:] @ vectors[0]
        per_source = defaultdict(list)
        for i, (key, _, _) in enumerate(candidates):
            per_source[key].append(i)
        chosen = []
        for indices in per_source.values():
            indices.sort(key=lambda i: -relevance[i])
            # The best passage of an unrelated source is kept so the report can show it was checked.
            chosen += [i for i in indices[:PASSAGES_PER_SOURCE] if relevance[i] >= RELEVANCE_THRESHOLD] or indices[:1]
        related = [i for i in chosen if relevance[i] >= RELEVANCE_THRESHOLD]
        scores = dict(zip(related, nlp.nli([(candidates[i][2], claim.text) for i in related]))) if related else {}
        reviews = [i for i in related if candidates[i][1].source_type == "fact_check"]
        for i, reverse in zip(reviews, nlp.nli([(claim.text, candidates[i][2]) for i in reviews]) if reviews else []):
            scores[i] = {**scores[i], "claim_entails_review": reverse["entailment"]}
        # Labels such as "Unproven" are too short for the stance model; only sentences are read.
        written = [i for i in reviews if len((candidates[i][1].rating or "").split()) >= 5]
        for i, stance in zip(written, nlp.nli([(candidates[i][1].rating, claim.text) for i in written]) if written else []):
            scores[i]["rating_contradicts"] = stance["contradiction"]
        for i in chosen:
            (key, _), hit, passage = candidates[i]
            quality = known[key].quality if key in known else sources.assess(hit.url, hit.published_at, hit.date_kind)
            rows.append({
                "i": i, "key": key, "hit": hit, "passage": passage, "relevance": round(float(relevance[i]), 3),
                "scores": scores.get(i), "relation": _relation(hit, float(relevance[i]), scores.get(i), passage),
                "quality": quality, "domain": quality["domain"], "vector": vectors[1 + i],
                "headline": " ".join(re.findall(r"[a-z0-9]+", hit.title.lower())),
                "wire": set(WIRE.findall(" ".join(hit.passages))) | WIRE_DOMAINS.get(quality["domain"], set()),
            })
        order = {"supports": 0, "contradicts": 1, "context": 2, "unrelated": 3}
        rows.sort(key=lambda r: (order[r["relation"]], -r["relevance"]))
        for row, group in zip(rows, _groups(rows, [r["vector"] for r in rows])):
            row["group"] = group

    # Only now, so that a failure above loses nothing and the database is not locked while services answer.
    _reset(db, claim)
    for position, row in enumerate(rows, 1):
        hit, key = row["hit"], row["key"]
        if key in known:
            known[key].retrieved_at = _now()
        else:
            known[key] = ClaimSource(
                run_id=run.id, url=hit.url, domain=sources.hostname(hit.url), title=hit.title[:1000],
                publisher=(hit.publisher or sources.hostname(hit.url))[:255], published_at=(hit.published_at or None) and hit.published_at[:40],
                date_kind=hit.date_kind, source_type=hit.source_type, provider=hit.provider,
                quality={**row["quality"], "publisher_basis": "provider" if hit.publisher else "web address"},
            )
            run.sources.append(known[key])
        row["evidence"] = ClaimEvidence(
            position=position, source=known[key], excerpt=row["passage"], relation=row["relation"],
            relevance=row["relevance"], scores=row["scores"], independence_group=row["group"],
            query=hit.queries[0], rating=hit.rating,
        )
        claim.evidence.append(row["evidence"])
    db.flush()  # assigns evidence ids for the assessment

    claim.assessment = ClaimAssessment(**reason.assess(_claim_dict(claim), [
        {"ref": f"E{r['evidence'].position}", "id": r["evidence"].id, "relation": r["relation"],
         "tier": r["quality"]["tier"], "group": r["group"]}
        for r in rows
    ], status))
    return claim.assessment.research_complete


def _reset(db, claim: Claim):
    claim.evidence.clear()
    claim.assessment = None
    db.flush()


def run_research(run_id: str, resume: bool = False):
    try:
        _run_research(run_id, resume)
    except Exception:
        log.exception("Claim research run %s failed", run_id)
        _end_failed(run_id)
    finally:
        _cancelled.discard(run_id)


def _end_failed(run_id: str):
    """Otherwise the run would look busy forever and refuse every retry."""
    for wait in (1, 5, None):
        try:
            with SessionLocal() as db:
                run = db.get(ClaimRun, run_id)
                run.status, run.finished_at = "failed", _now()
                run.error = "Research stopped unexpectedly. What was found before is kept. See the server log."
                _sync_status(run.investigation, run)
                db.commit()
            return
        except Exception:
            log.exception("The end of claim research %s could not be stored", run_id)
            if wait:
                time.sleep(wait)


def _run_research(run_id: str, resume: bool):
    with SessionLocal() as db:
        run = db.get(ClaimRun, run_id)
        if run.status != "researching":  # queued twice, and already done
            return
        complete, cancelled = True, False
        retry = resume or run.config.get("retry", False)
        for claim in [c for c in run.claims if (_incomplete(c) if retry else c.selected)]:
            if _stopping.is_set():
                return  # stays "researching" and continues at the next start
            if run_id in _cancelled:
                complete, cancelled = False, True
                break
            known = {sources.normalize_url(s.url): s for s in run.sources}
            try:
                complete &= research_claim(db, run, claim, known)
                db.commit()
            except Exception as exc:
                log.exception("Claim research failed for claim %s", claim.id)
                db.rollback()
                complete = False
                if claim.assessment:  # an earlier result, still marked as it was
                    continue
                _reset(db, claim)
                claim.assessment = ClaimAssessment(
                    outcome="inconclusive", rule=reason.RULES["inconclusive"],
                    explanation=f"Research failed ({type(exc).__name__}). See the server log. Nothing was concluded about this claim.",
                    evidence_ids=[], research_complete=False, provider_status={}, indicators={},
                    limitations=[], unresolved_questions=["Run the research again once the error is fixed."],
                )
                db.commit()
        run.status = "completed" if complete else "failed"
        run.error = None if complete else "Research was cancelled before every claim was checked." if cancelled else "Research is incomplete: a provider failed or timed out. See each claim."
        run.finished_at = _now()
        _sync_status(run.investigation, run)
        db.commit()
