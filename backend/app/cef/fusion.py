"""Cross-modal Evidence Fusion, explainable baseline.

Fixed rules over normalized findings. There is no learned weighting and no combined probability, because no labelled
multimodal data exists to fit or test one. It has not been compared with other methods.
"""

VERSION = "cef-baseline/1"
LABELS = {
    "claim_contradicted": "Sources contradict the claim",
    "media_likely_synthetic": "Media shows signs of being AI-generated",
    "possible_out_of_context": "Media may not belong with the claim",
    "conflicting_evidence": "The evidence conflicts",
    "supported_no_concerns": "Sources support the claim and no media concern was found",
    "insufficient_evidence": "Not enough evidence to decide",
}
LIMITS = [
    "The assessment follows fixed rules. It is a guide for a human investigator, not a verdict.",
    "No confidence percentage is given, because the fusion has not been calibrated or evaluated on labelled cases.",
    "A media concern does not make a claim false, and a supported claim does not make the media genuine.",
]


def _item(id, modality, component, finding, signal, strength="weak", **extra) -> dict:
    """signal: supports / against (the claim), authenticity_concern, context_concern, conflict, neutral, missing"""
    return {"id": id, "modality": modality, "component": component, "finding": finding, "signal": signal, "strength": strength,
            "claim_id": None, "evidence_id": None, "score": None, "urls": [], **extra}


def normalize(claims: list[dict], media: list[dict], links: list[dict], provenance: list[dict]) -> list[dict]:
    items = []
    add = lambda *a, **k: items.append(_item(f"F{len(items) + 1}", *a, **k))  # noqa: E731
    for c in claims:
        base = {"claim_id": c["id"], "urls": c["urls"]}
        strength = c["strength"] if c["strength"] in ("moderate", "strong") else "weak"
        if c["category"] != "verifiable":
            add("text", "claim check", "This statement is not a checkable fact.", "neutral", **base)
        elif not c["complete"]:
            add("text", "source research", "Research for this claim is missing or incomplete.", "missing", **base)
        elif c["outcome"] == "supported":
            add("text", "source research", c["explanation"], "supports", strength, **base)
        elif c["outcome"] == "contradicted":
            add("text", "source research", c["explanation"], "against", strength, **base)
        elif c["outcome"] == "mixed":
            add("text", "source research", c["explanation"], "conflict", strength, **base)
        else:
            add("text", "source research", c["explanation"], "missing", **base)
    for m in media:
        base = {"evidence_id": m["evidence_id"], "score": m["score"]}
        name = m["filename"]
        if m["error"] or m["verdict"] in (None, "not_scored"):
            add(m["kind"], "authenticity check", f"{name} could not be scored.", "missing", **base)
        elif m["verdict"] in ("likely_ai", "likely_synthetic"):
            # The still-image detector has a measured error rate; frame aggregation and the speech model do not.
            add(m["kind"], "authenticity check", f"{name}: {m['reason']}", "authenticity_concern", "moderate" if m["kind"] == "image" else "weak", **base)
        elif m["verdict"] == "likely_not_ai":
            add(m["kind"], "authenticity check", f"{name}: no strong sign of AI generation. Edits and reuse are not excluded.", "neutral", **base)
        else:
            add(m["kind"], "authenticity check", f"{name}: the authenticity check was inconclusive.", "missing", **base)
    matched = {link["evidence_id"] for link in links if link["relation"] == "related"}
    for link in links:
        base = {"evidence_id": link["evidence_id"], "claim_id": link["claim_id"], "score": link["similarity"]}
        if link["relation"] == "unrelated" and link["evidence_id"] in matched:
            # Text with several claims often illustrates only one of them.
            add("cross-modal", "image-claim match", "The picture does not show this claim, but it does relate to another one in the text.", "neutral", **base)
        elif link["relation"] == "unrelated":
            add("cross-modal", "image-claim match", "The picture does not appear to show what the claim describes.", "context_concern", **base)
        elif link["relation"] == "related":
            add("cross-modal", "image-claim match", "The picture and the claim share a topic. This does not confirm the claim, the place or the date.", "neutral", **base)
        else:
            add("cross-modal", "image-claim match", "The picture's relation to the claim is unclear.", "missing", **base)
    for p in provenance:
        base = {"evidence_id": p["evidence_id"]}
        for note in p["notes"]:
            generated = "generator" in note or "generative AI" in note or "generation tools" in note
            add("metadata", "provenance", note, "authenticity_concern" if generated else "neutral", **base)
        if p["kind"] == "image" and not p["metadata"]:
            add("metadata", "provenance", f"{p['filename']} carries no origin metadata. This is common and proves nothing.", "missing", **base)
        for check in p["claim_checks"]:
            for what in ("date", "place"):
                status, reason = check[what]["status"], check[what]["reason"]
                signal = {"possible_mismatch": "context_concern", "not_checkable": "missing"}.get(status, "neutral")
                if status != "not_applicable":
                    add("metadata", f"{what} check", reason, signal, claim_id=check["claim_id"], **base)
    return items


def relationships(items: list[dict]) -> list[dict]:
    out = []

    def relate(a, b, kind, text):
        out.append({"from": a["id"], "to": b["id"], "kind": kind, "explanation": text})

    for i, a in enumerate(items):
        for b in items[i + 1 :]:
            same_file = a["evidence_id"] and a["evidence_id"] == b["evidence_id"]
            same_claim = a["claim_id"] and a["claim_id"] == b["claim_id"]
            signals = {a["signal"], b["signal"]}
            if same_claim and signals == {"supports", "context_concern"}:
                relate(a, b, "conflicts", "Sources support the claim, but this file may not illustrate it.")
            elif same_claim and signals == {"against", "context_concern"}:
                relate(a, b, "corroborates", "Sources contradict the claim and the file may not belong with it.")
            elif same_file and a["signal"] == b["signal"] == "authenticity_concern":
                relate(a, b, "corroborates", "Two different checks raise an authenticity concern about this file.")
            elif same_file and a["component"] != b["component"] and signals == {"authenticity_concern", "neutral"} and {a["component"], b["component"]} == {"authenticity check", "provenance"}:
                relate(a, b, "conflicts", "The pixel check and the file's metadata point in different directions.")
            elif same_file and same_claim and a["signal"] == b["signal"] == "context_concern":
                relate(a, b, "corroborates", "Two different checks suggest the file may not belong with the claim.")
    return out


def assess(items: list[dict]) -> dict:
    by = lambda s: [i for i in items if i["signal"] == s]  # noqa: E731
    against, supports, mixed = by("against"), by("supports"), by("conflict")
    synthetic, context, missing = by("authenticity_concern"), by("context_concern"), by("missing")
    concerns = synthetic + context
    if mixed or (against and supports):
        label, basis = "conflicting_evidence", mixed + against + supports
        why = "Qualifying sources disagree, or some claims are supported while others are contradicted."
    elif against:
        label, basis, why = "claim_contradicted", against, "Qualifying sources contradict the claim."
    elif synthetic:
        label, basis, why = "media_likely_synthetic", synthetic, "At least one authenticity check raised a concern about a file."
    elif context:
        label, basis, why = "possible_out_of_context", context, "At least one check suggests a file may not belong with the claim."
    elif supports:
        label, basis, why = "supported_no_concerns", supports, "Qualifying sources support the claim, and no check raised a concern."
    else:
        label, basis, why = "insufficient_evidence", missing, "No check gave a finding strong enough to decide."
    also = [i for i in concerns if i not in basis]
    if also:
        why += " Separately, " + ("a file raised a concern." if len({i["evidence_id"] for i in also}) == 1 else "several files raised concerns.")
    # Agreement between different components raises the level; missing checks cap it.
    levels = {"weak": 1, "moderate": 2, "strong": 3}
    level = max((levels[i["strength"]] for i in basis), default=0) if label not in ("insufficient_evidence", "conflicting_evidence") else 0
    if level and len({i["component"] for i in basis}) > 1:
        level = min(level + 1, 3)
    if missing:
        level = min(level, 2)
    uncertainty = [f"{len(missing)} check(s) gave no usable finding."] if missing else []
    if any(i["component"] == "image-claim match" for i in items):
        uncertainty.append("Image-claim cut-offs come from development samples, not human-reviewed pairs.")
    if any(i["modality"] in ("video", "audio") and i["component"] == "authenticity check" for i in items):
        uncertainty.append("The video and audio checks are prototypes.")
    if len([i for i in basis if i["strength"] == "weak"]) == len(basis) and basis:
        uncertainty.append("The assessment rests only on weak findings.")
    return {"label": label, "title": LABELS[label], "explanation": why, "support_level": ("none", "weak", "moderate", "strong")[level],
            "basis": [i["id"] for i in basis], "uncertainty": uncertainty}


def fuse(claims: list[dict], media: list[dict], links: list[dict], provenance: list[dict]) -> dict:
    items = normalize(claims, media, links, provenance)
    missing = [i["finding"] for i in items if i["signal"] == "missing"]
    if not claims:
        missing.append("No claim was given, so the media was not compared with one.")
    if not media:
        missing.append("No media was given, so only the text was checked.")
    if claims and any(m["kind"] != "image" for m in media):
        missing.append("Video and audio content is not compared with the claim. Only still images are.")
    relations = relationships(items)
    return {
        "version": VERSION, "assessment": assess(items), "findings": items, "relationships": relations,
        "contradictions": [r for r in relations if r["kind"] == "conflicts"], "missing_evidence": list(dict.fromkeys(missing)),
        "limitations": LIMITS,
    }
