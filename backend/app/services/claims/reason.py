"""Evidence reasoning: fixed rules over stored evidence. No language model decides the outcome.

"Qualifying" evidence comes from official, peer-reviewed, fact-checking, established news or reference sources
and passed the stance threshold. Sources in one independence group (same publisher, or near-identical text
that likely repeats one original report) count once.
"""

from app.services.claims.research import ENV
from app.services.claims.sources import PRIMARY, STRONG

RULES_VERSION = "claim-rules-2"
QUALIFYING = STRONG | {"reference"}
RULES = {
    "supported": "At least one primary source, or two independent qualifying sources including a strong one, support the claim, and no comparable source contradicts it.",
    "contradicted": "At least one primary source, or two independent qualifying sources including a strong one, contradict the claim, and no comparable source supports it.",
    "mixed": "Enough qualifying sources point both ways that neither side can be ignored.",
    "inconclusive": "Not enough independent qualifying evidence on either side.",
    "not_verifiable": "Only verifiable factual claims are researched.",
}
PROVIDER_NAMES = {"wikipedia": "Wikipedia", "web": "Web search", "fact_check": "Fact-check search"}


def _side(items: list[dict]) -> dict:
    qualifying = [e for e in items if e["tier"] in QUALIFYING]
    groups = {e["group"] for e in qualifying}
    strong = any(e["tier"] in STRONG for e in qualifying)
    primary = any(e["tier"] in PRIMARY for e in qualifying)
    return {
        "items": qualifying,
        "groups": len(groups),
        "strong": strong,
        "enough": primary or (len(groups) >= 2 and strong),
        "primary": primary,
        "weak": len(items) - len(qualifying),
    }


def _strength(outcome: str, support: dict, contra: dict) -> tuple[str, str]:
    """How much independent, qualifying evidence there is. A count of sources, not a probability."""
    if outcome == "mixed":
        return "conflicting", "Qualifying sources point both ways."
    side = support if outcome == "supported" else contra if outcome == "contradicted" else None
    if side is None:
        direct = support["groups"] + contra["groups"]
        if not direct:
            return "none", "No qualifying source directly supports or contradicts the claim."
        return "weak", f"{direct} independent qualifying source group(s) speak to the claim directly, below what the rules require."
    if side["primary"] and side["groups"] >= 2:
        return "strong", f"A primary source and {side['groups']} independent qualifying source groups agree."
    return "moderate", f"{'A primary source' if side['primary'] else str(side['groups']) + ' independent qualifying source groups'} meet the rule."


def _refs(items: list[dict]) -> str:
    return ", ".join(f"[{e['ref']}]" for e in items)


def assess(claim: dict, evidence: list[dict], provider_status: dict[str, str]) -> dict:
    """claim: category, specific, entities. evidence: ref, id, relation, tier, group. Returns the assessment record."""
    if claim["category"] != "verifiable":
        return {
            "outcome": "not_verifiable", "rule": RULES["not_verifiable"], "evidence_ids": [],
            "explanation": f"Classified as {claim['category']}, so it was not researched. {' '.join(claim['reasons'])}",
            "research_complete": True, "provider_status": {}, "indicators": {},
            "limitations": [], "unresolved_questions": [],
        }

    support = _side([e for e in evidence if e["relation"] == "supports"])
    contra = _side([e for e in evidence if e["relation"] == "contradicts"])
    context = [e for e in evidence if e["relation"] == "context"]
    failed = {p: s for p, s in provider_status.items() if s == "timeout" or s.startswith("error")}
    missing = [p for p, s in provider_status.items() if s == "not_configured"]
    searched = [PROVIDER_NAMES[p] for p, s in provider_status.items() if s in ("ok", "no_results")]

    if support["enough"] and (contra["enough"] or contra["strong"]) or contra["enough"] and support["strong"]:
        outcome, used = "mixed", support["items"] + contra["items"]
        text = f"Qualifying sources support the claim ({_refs(support['items'])}) and others contradict it ({_refs(contra['items'])})."
    elif support["enough"]:
        outcome, used = "supported", support["items"]
        text = f"{support['groups']} independent qualifying source group(s) support the claim: {_refs(used)}."
    elif contra["enough"]:
        outcome, used = "contradicted", contra["items"]
        text = f"{contra['groups']} independent qualifying source group(s) contradict the claim: {_refs(used)}."
    else:
        outcome, used = "inconclusive", support["items"] + contra["items"] + context
        if not any(e["relation"] != "unrelated" for e in evidence):
            text = "No relevant evidence was found" + (f" by {', '.join(searched)}" if searched else "") + "."
            text += " Not finding evidence is not evidence that the claim is false."
        else:
            text = (
                f"Found {len(support['items'])} qualifying supporting and {len(contra['items'])} qualifying contradicting passage(s) "
                f"from {support['groups']} and {contra['groups']} independent source group(s), which does not meet the rule."
            )
            if support["weak"] or contra["weak"]:
                text += f" {support['weak'] + contra['weak']} passage(s) from unknown, user-generated or preprint sources were not counted."
            if context:
                text += f" {len(context)} passage(s) give related context only: {_refs(context)}."
    if outcome in ("supported", "contradicted"):
        other = contra if outcome == "supported" else support
        if other["weak"]:
            text += f" {other['weak']} passage(s) from sources outside the qualifying list point the other way."
    if failed:
        text += " Research is incomplete: " + ", ".join(f"{PROVIDER_NAMES[p]} {s}" for p, s in failed.items()) + "."

    strength, strength_reason = _strength(outcome, support, contra)
    limitations = [
        "Stance comes from a general natural language inference model with an uncalibrated 0.7 threshold; it can misread negation, sarcasm and partial matches.",
        "'Supported' means the sources found agree with the claim. It is not proof that the claim is true.",
    ]
    limitations += [f"{PROVIDER_NAMES[p]} was not run: set {ENV[p]} to enable it." for p in missing]
    unresolved = []
    groups = {e["group"] for e in claim["entities"]}
    if groups & {"numbers"}:
        unresolved.append("The stance model does not compare numbers exactly. Check figures against the cited excerpts.")
    if "dates" not in groups:
        unresolved.append("The claim has no date. When is it supposed to be true?")
    if not groups & {"locations", "people", "organizations", "groups"}:
        unresolved.append("The claim names no person, organization or place. Which one does it refer to?")
    if outcome == "mixed":
        unresolved.append("Sources disagree. Which is more recent and closer to the original data?")
    if outcome == "inconclusive" and (missing or failed):
        unresolved.append("Would the providers that did not run have found evidence?")

    return {
        "outcome": outcome,
        "rule": RULES[outcome],
        "explanation": text,
        "evidence_ids": [e["id"] for e in used],
        "research_complete": not failed,
        "provider_status": provider_status,
        "indicators": {
            "independent_supporting_groups": support["groups"],
            "independent_contradicting_groups": contra["groups"],
            "qualifying_supporting": len(support["items"]),
            "qualifying_contradicting": len(contra["items"]),
            "primary_sources": len({e["group"] for e in evidence if e["tier"] in PRIMARY and e["relation"] in ("supports", "contradicts")}),
            "contextual": len(context),
            "unrelated": len([e for e in evidence if e["relation"] == "unrelated"]),
            "evidence_strength": strength,
            "strength_reason": strength_reason,
            "rules_version": RULES_VERSION,
        },
        "limitations": limitations,
        "unresolved_questions": unresolved,
    }
