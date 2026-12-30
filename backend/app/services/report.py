"""Builds the investigation report, its evidence graph and the downloadable page, only from stored results."""

import logging
from datetime import datetime, timezone
from html import escape

from app.cef import cross_modal
from app.database.models import Claim, ClaimRun, Evidence, Investigation
from app.models.audio import speech
from app.models.image import detector, understanding
from app.models.text import nlp
from app.models.video import frames
from app.services.claims.reason import PROVIDER_NAMES, QUALIFYING
from app.services.claims.sources import PRIMARY, STRONG

log = logging.getLogger("uvicorn.error")

AI_REASON = "the AI-generation score is {:.0%}, above the detector's cut-off."


def claim_input(claim: Claim) -> dict:
    a = claim.assessment
    return {
        "id": claim.id, "category": claim.category, "outcome": a.outcome if a else None,
        "complete": bool(a and a.research_complete), "explanation": a.explanation if a else "",
        "strength": (a.indicators or {}).get("evidence_strength") if a else None,
        "urls": sorted({e.source.url for e in claim.evidence if a and e.id in a.evidence_ids}),
    }


def media_input(evidence: Evidence) -> dict:
    found = evidence.analysis.findings if evidence.analysis else None
    out = {"evidence_id": evidence.id, "kind": evidence.kind, "filename": evidence.filename, "error": not found, "verdict": None, "score": None, "reason": ""}
    if not found:
        return out
    if evidence.kind == "video":
        summary = found["summary"]
        sound = (found.get("audio_track") or {}).get("detector", {})
        if sound.get("verdict") == "likely_synthetic":
            verdict = summary["verdict"] if summary["verdict"] == "likely_ai" else "likely_synthetic"
            return out | {"verdict": verdict, "score": summary["median_probability"], "reason": f"{summary['reason']} The voice was flagged as synthetic."}
        return out | {"verdict": summary["verdict"], "score": summary["median_probability"], "reason": summary["reason"]}
    result = found["detector"]
    score = result.get("probability") if evidence.kind == "image" else result["score"]
    reason = AI_REASON.format(score) if evidence.kind == "image" and score is not None else result.get("reason", "")
    return out | {"verdict": result["verdict"], "score": score, "reason": reason}


def _sources(run: ClaimRun | None) -> list[dict]:
    rows = {}
    for claim in run.claims if run else []:
        for e in claim.evidence:
            if e.relation == "unrelated":
                continue
            s = e.source
            row = rows.setdefault(s.id, {
                "id": s.id, "url": s.url, "title": s.title, "publisher": s.publisher, "published_at": s.published_at,
                "date_kind": s.date_kind, "provider": s.provider,
                "source_type": s.source_type, "tier": s.quality.get("tier"), "retrieved_at": s.retrieved_at.replace(tzinfo=timezone.utc).isoformat(), "relations": [],
            })
            row["relations"].append({"claim_id": claim.id, "position": e.position, "relation": e.relation, "excerpt": e.excerpt[:600], "rating": e.rating})
    return list(rows.values())


UNSEARCHED = "Not every research service was searched"


def _unsearched(run: ClaimRun | None) -> list[str]:
    """One sentence naming the research services that gave no answer for at least one claim."""
    gaps = {}
    for claim in run.claims if run else []:
        for name, status in (claim.assessment.provider_status if claim.assessment else {}).items():
            if status not in ("ok", "no_results"):
                gaps[PROVIDER_NAMES[name]] = {"not_configured": "no API key", "disabled": "switched off"}.get(status, "did not answer")
    if not gaps:
        return []
    return [f"{UNSEARCHED}: {', '.join(f'{n} ({why})' for n, why in gaps.items())}. The result reflects only the services that answered."]


def _unfinished(outputs: dict) -> list[str]:
    return [f"The {o['agent']} did not finish its work, so this report may lack evidence. {o['summary']}" for o in outputs.values() if o["status"] in ("partial", "failed")]


def graph(claims: list[dict], media: list[dict], links: list[dict], records: list[dict], sources: list[dict]) -> dict:
    nodes, edges = [], []
    for c in claims:
        nodes.append({"id": c["id"], "type": "claim", "label": c["text"], "status": c["outcome"] or c["category"]})
    for m in media:
        nodes.append({"id": m["evidence_id"], "type": m["kind"], "label": m["filename"], "status": m["verdict"] or "not analyzed"})
    for s in sources:
        nodes.append({"id": s["id"], "type": "source", "label": s["title"] or s["url"], "status": s["tier"], "url": s["url"]})
        # One edge per claim; a source with several passages keeps its strongest stance.
        order = {"contradicts": 0, "supports": 1, "context": 2}
        for claim_id in dict.fromkeys(r["claim_id"] for r in s["relations"]):
            relation = min((r["relation"] for r in s["relations"] if r["claim_id"] == claim_id), key=order.get)
            edges.append({"from": s["id"], "to": claim_id, "relation": relation})
    for link in links:
        edges.append({"from": link["evidence_id"], "to": link["claim_id"], "relation": link["relation"], "score": link["similarity"]})
    for r in records:
        node = f"provenance-{r['evidence_id']}"
        described = ", ".join(f"{k}: {v}" for k, v in r["metadata"].items()) or "No origin metadata"
        nodes.append({"id": node, "type": "provenance", "label": described, "status": f"SHA-256 {r['sha256'][:12]}"})
        edges.append({"from": node, "to": r["evidence_id"], "relation": "origin of"})
    return {"nodes": nodes, "edges": edges}


def _connect(investigation: Investigation, run: ClaimRun | None, links: list[dict], records: list[dict], fused: dict) -> dict | None:
    try:
        return cross_modal.connect(investigation, run, links, records, fused)
    except Exception:  # it only explains the report, so the report is still useful without it
        log.exception("Connecting the evidence failed for investigation %s", investigation.id)
        return None


def _add_relations(drawn: dict, connected: dict | None):
    """Relations that join two boxes and are not drawn yet. Passages and picture matches already are."""
    nodes = {n["id"] for n in drawn["nodes"]}
    for r in (connected or {}).get("relations", []):
        if r["type"] not in ("passage", "picture") and r["from"] in nodes and r["to"] in nodes:
            drawn["edges"].append({"from": r["from"], "to": r["to"], "relation": f"{r['type']}: {r['stance']}", "relation_id": r["id"]})


def build(investigation: Investigation, run: ClaimRun | None, outputs: dict) -> dict:
    fused = outputs.get("evidence_reasoning", {})
    if fused.get("status") != "completed":
        raise ValueError("The evidence reasoning step did not finish")
    links = outputs.get("image_analysis", {}).get("data", {}).get("links", [])
    records = outputs.get("provenance", {}).get("data", {}).get("records", [])
    claims = [{**claim_input(c), "text": c.text} for c in (run.claims if run else [])]
    media = [media_input(e) | {"sha256": e.sha256, "credentials": ((e.analysis and e.analysis.findings) or {}).get("credentials")} for e in investigation.evidence]
    sources = _sources(run)
    known = {s["url"] for s in sources}
    for finding in fused["data"]["findings"]:
        if not known.issuperset(finding["urls"]):
            raise ValueError("A finding cites a source that is not stored")
    kinds = {m["kind"] for m in media}
    assessment = fused["data"]["assessment"]
    fusion = {**fused["data"], "assessment": {**assessment, "uncertainty": _unsearched(run) + _unfinished(outputs) + assessment["uncertainty"]}}
    connected = _connect(investigation, run, links, records, fused["data"])
    drawn = graph(claims, media, links, records, sources)
    _add_relations(drawn, connected)
    return {
        "schema_version": "investigation-report/1", "investigation_id": investigation.id,
        "generated_at": datetime.now(timezone.utc).isoformat(), "claim_text": investigation.claim, "claim_run_id": run.id if run else None,
        "fusion": fusion, "claims": claims, "media": media, "links": links, "provenance": records, "sources": sources,
        "steps": [{"agent": o["agent"], "status": o["status"], "summary": o["summary"], "attempt": o["attempt"]} for o in outputs.values()],
        "graph": drawn, "cross_modal": connected,
        "models": ({"claims": nlp.CARD} if claims else {}) | ({"image": f"{detector.REPO}@{detector.REVISION[:8]}"} if kinds & {"image", "video"} else {})
        | ({"image-claim": f"{understanding.REPO}@{understanding.REVISION[:8]}"} if links else {})
        | ({"audio": f"{speech.REPO}@{speech.REVISION[:8]}"} if kinds & {"audio", "video"} else {}),
        "limitations": fused["data"]["limitations"]
        + (detector.CARD["limitations"][:1] if "image" in kinds else []) + (understanding.CARD["limitations"][:2] if links else [])
        + (frames.CARD["limitations"][:1] if "video" in kinds else []) + (speech.CARD["limitations"][:2] if kinds & {"audio", "video"} else []),
    }


def why_inconclusive(r: dict) -> dict[str, list[dict]]:
    """Reasons for each inconclusive claim, read from the saved report. They explain the outcome and never change or store anything."""
    found = {}
    for c in r["claims"]:
        if c["outcome"] != "inconclusive":
            continue
        rows = [{**x, "id": f"{s['id']}-{i}", "tier": s.get("tier"), "title": s["title"] or s["url"]}
                for s in r["sources"] for i, x in enumerate(s["relations"]) if x.get("claim_id") == c["id"]]
        reasons = found[c["id"]] = []

        def add(title: str, text: str, about=()):
            about = sorted(about, key=lambda x: x.get("position") or 0)
            reasons.append({"title": title, "text": text, "passages": [{"id": x["id"], "label": f"E{x['position']}" if x.get("position") else x["title"]} for x in about]})  # noqa: B023

        complete = c.get("complete", True)
        sided = [x for x in rows if x["relation"] in ("supports", "contradicts")]
        counted = [x for x in sided if x["tier"] in QUALIFYING]
        sides = [[x for x in counted if x["relation"] == side] for side in ("supports", "contradicts")]
        passages = lambda n: "1 passage" if n == 1 else f"{n} passages"  # noqa: E731
        # Without the publisher type or the written explanation, or with a primary source that should have decided, the saved data cannot give the reason.
        known = c.get("explanation") and all(x["tier"] for x in sided) and not any(x["tier"] in PRIMARY for x in counted)
        if known and all(sides):
            add("Conflicting evidence", f"Recognised sources point both ways ({len(sides[0])} supporting, {len(sides[1])} contradicting), and neither side has enough to decide.", counted)
        elif known and counted:
            n, side = len(counted), "support" if sides[0] else "contradict"
            # A strong source with a second independent one would have decided, so what is missing follows from the rules in reason.py.
            lack = ("they all count as one independent source" if n > 1 else "it is only one source") + ", and at least two are needed." if any(x["tier"] in STRONG for x in counted) \
                else f"{'they all come' if n > 1 else 'it comes'} from reference works. At least one stronger source, such as an official body or established news, is needed."
            add("Insufficient relevant evidence", f"{passages(n)} from recognised sources {side}{'s' * (n == 1)} the claim, but {lack}", counted)
        if known and (weak := [x for x in sided if x not in counted]):
            one = len(weak) == 1
            add("Insufficient relevant evidence", f"{passages(len(weak))} {'takes a side but was' if one else 'take a side but were'} not counted, because {'its source is' if one else 'their sources are'} not on the list of recognised publishers.", weak)
        if known and rows and not sided:
            add("Claim details could not be verified", f"No passage was read as confirming or contradicting the claim. {passages(len(rows)).capitalize()} gave background only.", rows)
        if known and complete and not rows:
            add("Insufficient relevant evidence", "No relevant passage was found. Finding nothing does not show that the claim is false.")
        if not complete:
            add("Limited source coverage", "Research did not finish for this claim, so sources may be missing.")
        elif any(u.startswith(UNSEARCHED) for u in r["fusion"]["assessment"]["uncertainty"]):
            add("Limited source coverage", f"{UNSEARCHED} in this investigation, so sources may be missing.")
        if not reasons:
            add("Reason not established", "The saved data does not show a precise reason for this outcome.")
    return found


def _link(url: str) -> str:
    # Provider results are untrusted: only web addresses become links.
    return f'<a href="{escape(url)}" rel="noreferrer">{escape(url)}</a>' if url.startswith(("https://", "http://")) else escape(url)


NO_CLAIM = "Claim association unavailable"
# The same words as on the investigation page (RunReport.tsx).
SIGNALS = {
    "supports": "Supports this claim", "against": "Contradicts this claim", "conflict": "Sources disagree about this claim", "neutral": "Neutral",
    "authenticity_concern": "Authenticity concern", "context_concern": "File may not belong with this claim", "missing": "No usable finding",
}
CUT_OFF = {"likely_not_ai": "at or below the detector's lower cut-off", "inconclusive": "between the detector's two cut-offs"}


def _reason(m: dict) -> str:
    """Saved reports say "above the detector's cut-off" for every scored image, so the page corrects it from the saved verdict."""
    if m["kind"] != "image" or m["verdict"] not in CUT_OFF:
        return m["reason"]
    return m["reason"].replace("above the detector's cut-off", CUT_OFF[m["verdict"]])


STATUS = {
    "completed": "Completed", "partial": "Partial: at least one step did not finish, so evidence may be missing",
    "failed": "Failed", "running": "Running", "cancelled": "Cancelled",
}
# source_type is saved in every report, provider only in newer ones. Each service has its own type.
SERVICES = {"encyclopedia": "Wikipedia", "web": "Web search (Tavily)", "fact_check": "Fact-check search (Google)"}
NOT_GIVEN = "not available"
# The same words as on the investigation page (Relations.tsx).
STANCES = {
    "supporting": "Supporting", "contradicting": "Contradicting", "contextual": "Background", "unrelated": "Unrelated", "insufficient": "Uncertain",
    "disagreement": "Disagreement", "missing_modality": "Nothing to compare", "unavailable": "Not available",
}
NATURES = {"quote": "Quoted text", "file_data": "Read from the file", "measurement": "Measured", "model": "Result of an AI model"}
CREDENTIALS = {"valid": "signed by a recognised signer", "invalid": "signature does not match the file", "missing": "none in this file",
               "unsupported": "not readable for this file type", "unverifiable": "cannot be verified"}


def _when(value) -> str:
    """A saved time in UTC, or a plain statement that there is none."""
    return f"{str(value)[:19].replace('T', ' ')} UTC" if value else "not recorded"


def to_html(r: dict, record: dict | None = None) -> str:
    """record: status and times of the run, which are stored beside the report."""
    e = lambda v: escape(str(v))  # noqa: E731
    items = lambda rows: "<ul>" + "".join(f"<li>{x}</li>" for x in rows) + "</ul>" if (rows := list(rows)) else "<p>None.</p>"  # noqa: E731
    fused, a = r["fusion"], r["fusion"]["assessment"]
    claims = {c["id"]: c for c in r["claims"]}
    names = {c["id"]: f"Claim {n}: {e(c['text'])}" for n, c in enumerate(r["claims"], 1)}
    findings = {f["id"]: f for f in fused["findings"]}
    reasons = why_inconclusive(r)
    # Anything without a known claim is listed apart and never given to another claim.
    belongs = lambda x, claim_id: x.get("claim_id") == claim_id if claim_id else x.get("claim_id") not in names  # noqa: E731

    def outcome(c: dict) -> str:
        return f"<b>{e((c['outcome'] or 'no outcome saved').replace('_', ' '))}</b>" + ("" if c.get("complete", True) else " (research incomplete)")

    def about(rows, show_outcome=False) -> str:
        """The claims that these findings are saved with."""
        return "".join(f"<br>{names[i]}" + (f" {outcome(claims[i])}" if show_outcome else "") for i in names if any(belongs(f, i) for f in rows))

    def section(claim_id: str | None) -> str:
        rows = [f for f in fused["findings"] if belongs(f, claim_id)]
        if not claim_id and not rows:
            return ""
        c = claims.get(claim_id)
        head = f"{outcome(c)}. {e(c['explanation'])}" if c else "The saved report links these findings to no claim. Most describe a file."
        signal = lambda f: SIGNALS[f["signal"]] if c else SIGNALS[f["signal"]].replace("this claim", "an unknown claim")  # noqa: E731
        listed = items(f"{e(f['id'])}, {e(f['component'])}: <b>{signal(f)}</b><br>{e(f['finding'])}" for f in rows)
        return f"<section><h3>{names.get(claim_id, NO_CLAIM)}</h3><p>{head}</p>{why(reasons[claim_id]) if claim_id in reasons else ''}{listed}</section>"

    def why(rows: list[dict]) -> str:
        cited = lambda x: ", ".join(f'<a href="#passage-{e(p["id"])}">{e(p["label"])}</a>' for p in x["passages"])  # noqa: E731
        return "<h4>Why this is inconclusive</h4>" + items(f"<b>{e(x['title'])}.</b> {e(x['text'])}" + (f"<br><small>Passages: {cited(x)}</small>" if x["passages"] else "") for x in rows)

    def passage(x: dict, id: str) -> str:
        number = f"[E{x['position']}] " if x.get("position") else ""
        return f"<br><span id=\"passage-{e(id)}\">{number}<q>{e(x['excerpt'])}</q></span>" + (f" Rating by the fact-checker: <b>{e(x['rating'])}</b>" if x.get("rating") else "")

    def credentials(m: dict) -> str:
        c = m.get("credentials")  # not saved in reports made before M15
        return f"<br>Content Credentials: <b>{e(CREDENTIALS[c['status']])}</b>. {e(c['reason'])}" if c else ""

    def count(claim_id: str, which: str) -> int:
        return sum(x["relation"] == which and x.get("claim_id") == claim_id for s in r["sources"] for x in s["relations"])

    def reference(s: dict) -> str:
        dated = f"{s.get('date_kind') or 'dated'} {s['published_at'][:10]}" if s["published_at"] else f"publication date {NOT_GIVEN}"
        return (f"{e(s['title'] or 'Title ' + NOT_GIVEN)}<br>{_link(s['url'])}<br><small>Publisher: {e(s['publisher'] or NOT_GIVEN)}. "
                f"Found by: {e(SERVICES.get(s.get('source_type'), NOT_GIVEN))}. {e(dated[0].upper() + dated[1:])}. Retrieved: {e(_when(s.get('retrieved_at')))}.</small>")

    def stance(which: str) -> str:
        out = ""
        for claim_id in [*names, None]:
            found = [(s, quotes) for s in r["sources"] if (quotes := [(x, f"{s['id']}-{i}") for i, x in enumerate(s["relations"]) if x["relation"] == which and belongs(x, claim_id)])]
            if found:
                out += f"<section><h3>{names.get(claim_id, NO_CLAIM)}</h3>" + items(
                    f"{e(s['title'] or s['url'])} ({e(s['publisher'] or 'unknown publisher')}, {e(s['published_at'] or 'no date')})<br>{_link(s['url'])}"
                    + "".join(passage(*q) for q in quotes) for s, quotes in found) + "</section>"
        return out or "<p>None.</p>"

    def connections() -> str:
        found = r.get("cross_modal")
        if not found:  # reports made before M16
            return "<p>Not saved in this report.</p>"
        records = {x["id"]: x for x in found["records"]}

        def record(i: str) -> str:
            x = records[i]
            maker = f" ({e(x['provider'])}{' ' + e(x['version']) if x['version'] else ''})" if x["provider"] else ""
            return f"<br><small>{e(NATURES[x['nature']])}{maker}: {e(x['summary'])}</small>"

        out = ""
        for claim_id in [*names, None]:
            rows = [x for x in found["relations"] if x["type"] != "passage" and belongs(x, claim_id)]
            if rows:
                out += f"<section><h3>{names.get(claim_id, 'Files and missing parts')}</h3>" + items(
                    f"{e(x['id'])}: <b>{STANCES[x['stance']]}</b>. " + (f"{e(files[x['evidence_id']])}: " if x["evidence_id"] in files else "") + e(x["explanation"]) + "".join(map(record, x["evidence"])) for x in rows) + "</section>"
        shared = items(e(g["explanation"]) + "".join(map(record, g["evidence"])) for g in found["shared_origin"])
        return (out or "<p>None.</p>") + "<h3>Not independent of each other</h3>" + shared + items(map(e, found["limitations"]))

    files = {m["evidence_id"]: m["filename"] for m in r["media"]}
    basis = about([findings[i] for i in a["basis"] if i in findings], show_outcome=True)
    facts = [("Investigation", r["investigation_id"])]
    if record:
        facts += [("Status", STATUS[record["status"]]), ("Opened", _when(record["opened"])), ("Run started", _when(record["started"])), ("Run finished", _when(record["finished"]))]
    facts += [("Report written", _when(r["generated_at"])), ("Files", len(r["media"])), ("Claims", len(claims)),
              ("Passages", sum(len(s["relations"]) for s in r["sources"])), ("Sources", len(r["sources"]))]
    unfinished = [s for s in r["steps"] if s["status"] in ("partial", "failed")]
    numbered = any(x.get("position") for s in r["sources"] for x in s["relations"])
    cites = any("[E" in (c["explanation"] or "") for c in claims.values())
    table = lambda head, rows: f"<table><thead><tr>{''.join(f'<th scope=col>{h}</th>' for h in head)}</tr></thead><tbody>{''.join(rows)}</tbody></table>"  # noqa: E731
    parts = [
        "<h1>TruthLens AI investigation report</h1><table>" + "".join(f"<tr><th scope=row>{k}</th><td>{e(v)}</td></tr>" for k, v in facts) + "</table>",
        f"<h2>Submitted text</h2><p class=pre>{e(r['claim_text'])}</p>" if r.get("claim_text") else "",
        "<h2>Steps that did not finish</h2>" + items(f"{e(s['agent'])}: {e(s['status'])}. {e(s['summary'])}" for s in unfinished) if unfinished else "",
        f"<h2>{e(a['title'])}</h2><p>{e(a['explanation'])}</p>{f'<p><b>Claims behind this assessment</b>{basis}</p>' if basis else ''}<p>Support for this assessment: <b>{e(a['support_level'])}</b>. This is a rule-based level, not a probability.</p>",
        "<h3>Uncertainty</h3>" + items(map(e, a["uncertainty"])),
        "<h2>Claim summary</h2>" + table(("Claim", "Outcome", "Supporting passages", "Contradicting passages", "Background passages"), (
            f"<tr><td>{names[i]}</td><td>{outcome(c)}</td><td>{count(i, 'supports')}</td><td>{count(i, 'contradicts')}</td><td>{count(i, 'context')}</td></tr>" for i, c in claims.items()))
        + "<p><small>Outcomes follow fixed rules about recognised, independent sources, not the number of passages.</small></p>" if claims else "",
        "<h2>Claims and findings</h2>" + ("<p><small>Numbers such as [E1] cite passages. This older report did not save them.</small></p>" if cites and not numbered else "") + ("".join(map(section, [*names, None])) or "<p>None.</p>"),
        "<h2>Files</h2><p><small>A detector result is an indicator, not proof.</small></p>" + items(f"{e(m['filename'])} ({e(m['kind'])})<br><b>{e((m['verdict'] or 'not analyzed').replace('_', ' '))}</b>. {e(_reason(m))}{credentials(m)}<br><small>SHA-256 {e(m['sha256'])}</small>" for m in r["media"]),
        "<h2>Image and claim</h2>" + items(f"{names.get(x['claim_id'], NO_CLAIM)}<br><b>{e(x['relation'])}</b> (similarity {x['similarity']:.3f}, not a probability)" for x in r["links"]),
        "<h2>Conflicts between findings</h2>" + items(f"{e(x['from'])} and {e(x['to'])}: {e(x['explanation'])}"
              + (about([findings[i] for i in (x["from"], x["to"]) if i in findings]) or f"<br>{NO_CLAIM}") for x in fused["contradictions"]),
        "<h2>How the evidence connects</h2><p><small>This explains the stored results. It does not change the assessment.</small></p>" + connections(),
        "<h2>Missing evidence</h2>" + items(
            e(m) + about([f for f in fused["findings"] if f["signal"] == "missing" and f["finding"] == m]) for m in fused["missing_evidence"]),
        "<h2>Quoted passages</h2><p><small>Text in quotation marks was copied from the source. A model sorted it as supporting, contradicting or background, and sorts some passages wrongly.</small></p>",
        "<h2>Supporting sources</h2>" + stance("supports"), "<h2>Contradicting sources</h2>" + stance("contradicts"), "<h2>Background sources</h2>" + stance("context"),
        "<h2>Source references</h2>" + (f"<ol>{''.join(f'<li>{reference(s)}</li>' for s in r['sources'])}</ol>" if r["sources"] else "<p>None.</p>"),
        "<h2>Steps taken</h2>" + items(f"{e(s['agent'])}: {e(s['status'])}. {e(s['summary'])}" for s in r["steps"]),
        "<h2>Limitations</h2>" + items(map(e, r["limitations"])),
        "<h2>Models</h2>" + items(f"{e(k)}: {e(', '.join(v.values()) if isinstance(v, dict) else v)}" for k, v in r["models"].items()),
    ]
    style = "body{font:16px/1.5 system-ui,sans-serif;max-width:50rem;margin:2rem auto;padding:0 1rem;color:#14213a}li{margin:.5rem 0;overflow-wrap:anywhere}h2{margin-top:2rem}h3{font-size:1rem;margin-top:0}h4{font-size:1rem;margin:0}p,h3{overflow-wrap:anywhere}section{border:1px solid #cbd5e1;border-radius:6px;padding:1rem;margin:1rem 0}small,q{color:#475569}.pre{white-space:pre-wrap}table{border-collapse:collapse;width:100%;margin:1rem 0}th,td{border:1px solid #cbd5e1;padding:.4rem .6rem;text-align:left;vertical-align:top;overflow-wrap:anywhere}th{background:#f1f5f9;overflow-wrap:normal}@media print{body{margin:0;max-width:none}h2,h3{break-after:avoid}section,li{break-inside:avoid}tr{break-inside:avoid}}"
    return f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>TruthLens AI report</title><style>{style}</style></head><body>{"".join(parts)}</body></html>'
