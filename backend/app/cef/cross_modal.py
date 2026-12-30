"""Connects the stored evidence of one investigation: records of single observations, and relations that name the records behind them.

It explains and never decides: the assessment comes only from fusion.py, which does not read anything from here.
Nothing here says that a picture, a voice or a video supports or refutes a claim, because no check in this app can tell.
"""

from app.models.image import detector, understanding
from app.models.text import nlp

VERSION = "cross-modal/1"
AGREEMENT = "Agreement between checks is not proof."
LIMITS = [
    "Relations show how stored results refer to each other. They do not change the assessment and have not been tested on labelled cases.",
    AGREEMENT + " Results from the same model or the same publisher share its mistakes.",
    "A file that does not fit a claim is not thereby fake, and an AI-generated picture does not show that an event did not happen.",
]
# Findings of fusion.py that rest on one kind of file record.
COMPONENT_RECORDS = {
    "authenticity check": ("image", "frames", "voice"), "image-claim match": ("match",), "provenance": ("metadata",),
    "date check": ("date",), "place check": ("place",),
}


def _record(id, investigation, modality, nature, summary, reference, **extra) -> dict:
    """nature: quote (original text), file_data (read from the file), measurement, or model (an AI interpretation). Unknown fields stay None."""
    return {
        "id": id, "investigation_id": investigation.id, "claim_id": None, "evidence_id": None, "source_id": None, "modality": modality, "nature": nature,
        "summary": summary, "reference": reference, "time_range": None, "provider": None, "version": None, "raw_scores": {}, "classification": None,
        "status": "ok", "provenance": {}, "limitations": [], **extra,
    }


def _model(name: str | None) -> dict:
    provider, _, version = (name or "").partition("@")
    return {"provider": provider or None, "version": version or None}


def _passages(investigation, run) -> list[dict]:
    out = []
    for claim in run.claims if run else []:
        for e in claim.evidence:
            s, rated = e.source, e.rating is not None
            out.append(_record(
                f"passage:{e.id}", investigation, "text", "quote", e.excerpt[:600], {"table": "claim_evidence", "id": e.id},
                claim_id=claim.id, source_id=s.id, provider=s.provider, classification=e.relation, raw_scores=e.scores or {},
                provenance={"url": s.url, "title": s.title, "publisher": s.publisher, "published_at": s.published_at, "retrieved_at": s.retrieved_at.isoformat() if s.retrieved_at else None},
                limitations=["Sorted by the fact-checker's rating, not by reading the passage." if rated else f"Sorted by a model ({nlp.CARD['stance']}), which misreads some passages."],
            ))
    return out


def _file(investigation, e, links: list[dict], origin: dict | None) -> list[dict]:
    out, found = [], (e.analysis.findings if e.analysis else None)

    def add(key, nature, summary, claim_id=None, **extra):
        out.append(_record(f"{e.id}:{key}", investigation, e.kind, nature, summary, {"table": "image_analyses", "id": e.id, "part": key}, claim_id=claim_id, evidence_id=e.id,
                           provenance={"filename": e.filename, "sha256": e.sha256}, **extra))

    if not found:
        why = (e.analysis.error if e.analysis else None) or "The file has not been analyzed."
        add({"image": "image", "video": "frames", "audio": "voice"}[e.kind], "model", why, status="failed")
        found = {}
    if e.kind == "image" and found:
        d = found["detector"]
        scored = d.get("probability") is not None
        add("image", "model", f"AI score {d['probability'] * 100:.0f} of 100, not a probability." if scored else "The image could not be scored.", provider=d["model"], version=d["revision"][:8],
            raw_scores={"score": d["probability"], "model_output": d.get("raw_logit")} if scored else {}, classification=d["verdict"], status="ok" if scored else "not_scored",
            limitations=detector.CARD["limitations"][:1])
    if e.kind == "video" and found:
        s, times = found["summary"], [f["seconds"] for f in found["frames"]]
        scored = s["median_probability"] is not None
        add("frames", "model", s["reason"], **_model(found["card"].get("detector")), raw_scores={"median_score": s["median_probability"], "highest_score": s["highest_probability"]} if scored else {},
            classification=s["verdict"], status="ok" if scored else "not_scored", time_range=[min(times), max(times)] if times else None, limitations=found["card"]["limitations"][:2])
        for check in (found.get("temporal") or {}).get("checks", []):
            if check["key"] in ("track_timing", "lip_sync"):
                add(check["key"], "measurement", check["result"], provider="experimental video checks", version=found["temporal"]["version"],
                    status={"experimental": "ok", "failed": "failed"}.get(check["status"], "unavailable"), limitations=["Never tested on labelled videos."])
    sound = found if e.kind == "audio" else found.get("audio_track")
    if sound:
        d, windows = sound["detector"], sound["detector"].get("windows") or []
        length = sound["features"]["duration_seconds"]
        add("voice", "model", d["reason"], provider=sound["card"]["model"], version=sound["card"]["revision"][:8], raw_scores={"median_score": d["score"]} if d["score"] is not None else {},
            classification=d["verdict"], status="ok" if d["score"] is not None else "not_scored",
            time_range=[windows[0]["start"], min(windows[-1]["start"] + 8, length)] if windows else None, limitations=sound["card"]["limitations"][:2])
    elif e.kind == "video" and found:
        add("voice", "model", found.get("audio_error") or "This video has no sound.", status="failed" if found.get("audio_error") else "unavailable")
    if c := found.get("credentials"):
        details = {k: c[k] for k in ("signer", "signed_at", "tool") if c.get(k)}
        add("credentials", "file_data", c["reason"], provider="Content Credentials", version=c["library"], classification=c["status"], status="unavailable" if c["status"] == "unsupported" else "ok")
        out[-1]["provenance"] |= details
    for link in links:
        if link["evidence_id"] == e.id:
            add(f"match:{link['claim_id']}", "model", f"Similarity {link['similarity']:.3f} between picture and claim, not a probability.", link["claim_id"], **_model(f"{understanding.REPO}@{understanding.REVISION[:8]}"),
                raw_scores={"similarity": link["similarity"]}, classification=link["relation"], limitations=understanding.CARD["limitations"][:2])
    if origin:
        described = [f"{k}: {v}" for k, v in origin["metadata"].items()] + origin["notes"]
        add("metadata", "file_data", "; ".join(described) or "The file carries no origin data.", provider="file metadata", limitations=["Anyone can edit metadata."])
        for check in origin["claim_checks"]:
            for what in ("date", "place"):
                if check[what]["status"] != "not_applicable":
                    add(f"{what}:{check['claim_id']}", "file_data", check[what]["reason"], check["claim_id"], provider="file metadata", classification=check[what]["status"], limitations=["Anyone can edit metadata."])
    return out


def _relations(investigation, run, records: list[dict], fused: dict) -> list[dict]:
    out, known = [], {r["id"]: r for r in records}
    claims = run.claims if run else []

    def relate(type, stance, explanation, evidence=(), start=None, end=None, claim_id=None, evidence_id=None, findings=()):
        """stance: supporting, contradicting, contextual, unrelated, insufficient, disagreement, missing_modality or unavailable."""
        out.append({"id": f"R{len(out) + 1}", "type": type, "stance": stance, "explanation": explanation, "evidence": [i for i in evidence if i in known], "from": start, "to": end,
                    "claim_id": claim_id, "evidence_id": evidence_id, "findings": list(findings)})

    # Text to claim
    stances = {"supports": "supporting", "contradicts": "contradicting", "context": "contextual", "unrelated": "unrelated"}
    words = {"supports": "This passage was sorted as supporting the claim.", "contradicts": "This passage was sorted as contradicting the claim.",
             "context": "This passage gives background and was not counted for either side.", "unrelated": "This passage was found in the search but was sorted as unrelated."}
    for r in records:
        if r["nature"] == "quote":
            relate("passage", stances[r["classification"]], words[r["classification"]], [r["id"]], r["source_id"], r["claim_id"], r["claim_id"])
    cited = {}
    for c in claims:
        cited[c.id] = [f"passage:{i}" for i in (c.assessment.evidence_ids if c.assessment else [])]
        if c.category != "verifiable":
            continue
        if not c.assessment or not c.assessment.research_complete:
            relate("research", "unavailable", "Research for this claim is missing or incomplete, so sources may be missing.", cited[c.id], claim_id=c.id)
        elif c.assessment.outcome == "inconclusive":
            relate("research", "insufficient", "The passages found were not enough to decide.", [f"passage:{e.id}" for e in c.evidence if e.relation != "unrelated"], claim_id=c.id)

    # File to claim
    matches = {"related": ("contextual", "The picture and the claim share a topic. This does not confirm the claim, the place or the date."),
               "unrelated": ("unrelated", "The picture does not appear to show what the claim describes. That does not make the picture fake or the claim false."),
               "unclear": ("insufficient", "Whether the picture belongs to the claim is unclear.")}
    checks = {"consistent": "contextual", "possible_mismatch": "disagreement"}
    checkable = [c for c in claims if c.category == "verifiable"]
    for e in investigation.evidence:
        at = {"start": e.id, "evidence_id": e.id}
        if not claims:
            relate("connection", "missing_modality", "No claim was given, so this file could not be compared with one.", [], **at)
        elif not checkable:
            relate("connection", "insufficient", "The text has no checkable claim, so this file was not compared with one.", [], **at)
        elif e.kind != "image":
            relate("transcript", "unavailable", "Speech is not turned into text and moving pictures are not described, so this file is not connected with any claim.", [], **at)
        for c in checkable if e.kind == "image" else []:
            to = {**at, "end": c.id, "claim_id": c.id}
            if match := known.get(f"{e.id}:match:{c.id}"):
                stance, why = matches[match["classification"]]
                relate("picture", stance, why, [match["id"]], **to)
            else:
                relate("picture", "unavailable", "The picture and the claim were not compared, because that step did not finish.", [], **to)
            for what in ("date", "place"):
                if check := known.get(f"{e.id}:{what}:{c.id}"):
                    relate(what, checks.get(check["classification"], "insufficient"), check["summary"], [check["id"]], **to)

    # Within a file
    for e in investigation.evidence:
        at = {"start": e.id, "evidence_id": e.id}
        if not (e.analysis and e.analysis.findings):
            relate("analysis", "unavailable", "The analysis of this file failed or did not run, so its authenticity was not checked.", [r["id"] for r in records if r["evidence_id"] == e.id and r["status"] == "failed"], **at)
            continue
        if e.kind == "video":
            timing, lips = known.get(f"{e.id}:track_timing"), known.get(f"{e.id}:lip_sync")
            if known[f"{e.id}:voice"]["status"] == "unavailable":
                relate("sound_and_picture", "missing_modality", "The video has no sound, so there is nothing to compare with the picture.", [f"{e.id}:voice"], **at)
            elif timing and timing["status"] == "ok":
                relate("sound_and_picture", "insufficient", f"{timing['summary']} This check is experimental and cannot show manipulation.", [timing["id"]], **at)
            else:
                relate("sound_and_picture", "unavailable", "The timing of sound and picture was not measured.", [i["id"] for i in (timing,) if i], **at)
            relate("lip_sync", "unavailable", "Lips and speech are not compared. No tested model is available.", [i["id"] for i in (lips,) if i], **at)
        credentials = known.get(f"{e.id}:credentials")
        if not credentials:
            relate("credentials", "unavailable", "This file was analyzed before Content Credentials were checked.", [], **at)
        else:
            status = credentials["classification"]
            stance = {"valid": "supporting", "invalid": "disagreement", "unsupported": "unavailable"}.get(status, "insufficient")
            relate("credentials", stance, credentials["summary"], [credentials["id"]], **at)
        if f"{e.id}:metadata" not in known:
            relate("origin", "unavailable", "The file's origin data could not be read.", [], **at)

    # Image and video in one investigation
    for image in (e for e in investigation.evidence if e.kind == "image"):
        for video in (e for e in investigation.evidence if e.kind == "video"):
            both = [known.get(f"{image.id}:image"), known.get(f"{video.id}:frames")]
            if not all(r and r["status"] == "ok" for r in both):
                stance, why = "unavailable", "The picture and the video frames cannot be compared, because one of them has no score."
            else:
                same = both[0]["classification"] == both[1]["classification"]
                stance = "contextual" if same else "insufficient"
                why = (f"The same model gave the picture and the video frames {'the same' if same else 'different'} results. They are separate files, and "
                       + ("this counts as one opinion, not two." if same else "different results are no conflict.") + " Whether they show the same scene was not checked.")
            relate("picture_and_video", stance, why, [r["id"] for r in both if r], image.id, video.id)

    # Between findings of the assessment, traced back to what they rest on
    findings = {f["id"]: f for f in fused["findings"]}

    def behind(f: dict) -> list[str]:
        if f["component"] == "source research":
            return cited.get(f["claim_id"], [])
        kinds = COMPONENT_RECORDS.get(f["component"], ())
        return [i for k in kinds for i in (f"{f['evidence_id']}:{k}", f"{f['evidence_id']}:{k}:{f['claim_id']}") if i in known]

    for r in fused["relationships"]:
        a, b = findings[r["from"]], findings[r["to"]]
        stance, why = ("disagreement", r["explanation"]) if r["kind"] == "conflicts" else ("contextual", f"{r['explanation']} {AGREEMENT}")
        cleared = {a["component"], b["component"]} == {"authenticity check", "provenance"} and next(f for f in (a, b) if f["component"] == "provenance")["signal"] == "neutral"
        if stance == "disagreement" and cleared:
            stance, why = "insufficient", "This may not be a real conflict: the note in the file's metadata says nothing about AI generation."
        claim_id, evidence_id = a["claim_id"] or b["claim_id"], a["evidence_id"] or b["evidence_id"]
        relate("findings", stance, why, dict.fromkeys(behind(a) + behind(b)), evidence_id, claim_id, claim_id, evidence_id, [a["id"], b["id"]])
    if claims and not investigation.evidence:
        relate("connection", "missing_modality", "No file was given, so only the text was checked.")
    return out


def _shared(run, records: list[dict]) -> list[dict]:
    """Records that must not be counted as separate confirmations."""
    out, groups = [], {}
    for claim in run.claims if run else []:
        for e in claim.evidence:
            if e.relation != "unrelated":
                groups.setdefault(("publisher", claim.id, e.independence_group), []).append(f"passage:{e.id}")
    for r in records:
        if r["nature"] == "model" and r["status"] == "ok" and r["classification"] and ":match:" not in r["id"]:
            groups.setdefault(("model", None, r["provider"]), []).append(r["id"])
    files = {r["evidence_id"]: r for r in records if r["evidence_id"]}
    for r in files.values():
        groups.setdefault(("file", None, r["provenance"]["sha256"]), []).append(r["id"])
    why = {"publisher": "These passages come from the same publisher or repeat the same report. They count as one source.",
           "model": "The same model made these results, so they share its mistakes and do not confirm each other.",
           "file": "The same file was uploaded more than once. Its results are one result."}
    for (kind, claim_id, _), ids in groups.items():
        if len(ids) > 1:
            out.append({"kind": kind, "claim_id": claim_id, "explanation": why[kind], "evidence": ids})
    return out


def connect(investigation, run, links: list[dict], origins: list[dict], fused: dict) -> dict:
    by_file = {o["evidence_id"]: o for o in origins}
    records = _passages(investigation, run)
    for e in investigation.evidence:
        records += _file(investigation, e, links, by_file.get(e.id))
    return {"version": VERSION, "records": records, "relations": _relations(investigation, run, records, fused), "shared_origin": _shared(run, records), "limitations": LIMITS}
