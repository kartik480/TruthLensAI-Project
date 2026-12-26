"""Claim extraction and classification with spaCy and transparent rules. No LLM.

Every claim is an exact span of the submitted text (start and end offsets), so nothing is paraphrased.
Categories: verifiable, opinion, prediction, unclear. Only verifiable claims are researched.
"""

import re

from app.core.config import settings
from app.models.text import nlp

ENTITY_GROUPS = {
    "PERSON": "people", "ORG": "organizations", "GPE": "locations", "LOC": "locations", "FAC": "locations",
    "NORP": "groups", "DATE": "dates", "TIME": "dates", "PERCENT": "numbers", "MONEY": "numbers",
    "QUANTITY": "numbers", "CARDINAL": "numbers", "EVENT": "events", "LAW": "other", "PRODUCT": "other",
    "WORK_OF_ART": "other",
}
STANCE = re.compile(
    r"\b(i|we)\s+(really\s+)?(think|believe|feel|guess|suppose|reckon|doubt)\b|\bin\s+(my|our)\s+(opinion|view)\b"
    r"|\bpersonally\b|\bit\s+seems\b|\bif\s+you\s+ask\s+me\b",
    re.I,
)
SPECULATIVE_PHRASE = re.compile(
    r"\b(going\s+to|(is|are|was|were)\s+(expected|likely|predicted|forecast|set)\s+to|will\s+soon|could\s+soon"
    r"|probably|possibly|perhaps|maybe)\b",
    re.I,
)
SPECULATIVE_MODALS = {"will", "shall", "might", "may", "could", "would", "'ll"}
NORMATIVE_MODALS = {"should", "must", "ought"}
EVALUATIVE = {
    "best", "worst", "greatest", "terrible", "awful", "amazing", "wonderful", "beautiful", "ugly", "stupid",
    "disgraceful", "disgusting", "horrible", "fantastic", "incredible", "brilliant", "pathetic", "shameful",
    "evil", "useless", "overrated", "underrated", "boring", "delicious", "nice", "good", "bad", "great",
    "awesome", "ridiculous", "outrageous", "excellent", "poor", "lovely", "hateful", "genius", "idiotic",
}
VAGUE_SUBJECTS = {
    "it", "they", "he", "she", "this", "that", "these", "those", "someone", "somebody", "people", "everyone",
    "everybody", "things", "stuff", "some", "many", "nobody", "something", "everything", "we", "you", "i",
}
BULLET = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s+", re.M)


def _clauses(text: str):
    """(start, end) of each sentence; lines are split first so bullet lists without full stops still separate."""
    for line in re.finditer(r"[^\n]+", text):
        doc = nlp.parse(line.group())
        for sent in doc.sents:
            start, end = line.start() + sent.start_char, line.start() + sent.end_char
            bullet = BULLET.match(text, start, end)
            if bullet:
                start = bullet.end()
            while start < end and text[start].isspace():
                start += 1
            while end > start and text[end - 1].isspace():
                end -= 1
            if any(c.isalnum() for c in text[start:end]):
                yield start, end, sent


def classify(sent) -> tuple[str, bool, list[str], list[dict]]:
    """Return (category, specific, reasons, entities) for one spaCy sentence span."""
    text = sent.text.strip()
    entities = [
        {"text": e.text, "label": e.label_, "group": ENTITY_GROUPS[e.label_]}
        for e in sent.ents if e.label_ in ENTITY_GROUPS
    ]
    words = [t for t in sent if not t.is_punct and not t.is_space]
    groups = {e["group"] for e in entities}
    anchored = bool(groups & {"dates", "numbers"})
    modals = {t.lower_ for t in sent if t.tag_ == "MD"}

    subjects = [t for t in sent if t.dep_ in ("nsubj", "nsubjpass", "expl")]
    vague = [t.text for t in subjects if t.lower_ in VAGUE_SUBJECTS and t.ent_type_ == ""]
    concrete_subject = any(t.lower_ not in VAGUE_SUBJECTS for t in subjects)
    # The small model tags some verbs as nouns ("The Titanic sank in 1925"), but still finds their subject.
    has_verb = any(t.pos_ in ("VERB", "AUX") or t.dep_ in ("nsubj", "nsubjpass") for t in sent)
    specific = bool(entities) or (concrete_subject and has_verb and len(words) >= 3)
    reasons: list[str] = []

    if text.endswith("?"):
        return "unclear", False, ["A question, not a statement."], entities
    if STANCE.search(text):
        return "opinion", specific, ["Expresses the writer's personal view (for example 'I think')."], entities
    if modals & NORMATIVE_MODALS:
        return "opinion", specific, [f"Says what ought to happen ('{sorted(modals & NORMATIVE_MODALS)[0]}'), which is a judgment."], entities
    if modals & SPECULATIVE_MODALS or SPECULATIVE_PHRASE.search(text):
        word = sorted(modals & SPECULATIVE_MODALS)[0] if modals & SPECULATIVE_MODALS else SPECULATIVE_PHRASE.search(text).group()
        return "prediction", specific, [f"Speculates or predicts ('{word}'). Future events cannot be checked yet."], entities
    # Words inside names ("Great Wall", "Good Morning America") are not judgments.
    evaluative = sorted({t.lower_ for t in words if t.lower_ in EVALUATIVE and not t.ent_type_ and t.pos_ != "PROPN"})
    if evaluative and not anchored:
        return "opinion", specific, [f"Relies on subjective wording ('{evaluative[0]}') with no measurable fact."], entities
    if not has_verb or len(words) < 3:
        return "unclear", False, ["Too short or not a complete statement."], entities
    if not specific:
        who = f" ('{vague[0]}')" if vague else ""
        return "unclear", False, [f"Does not say specifically who or what{who}, so there is nothing concrete to check."], entities

    if entities:
        named = ", ".join(sorted(groups))
        reasons.append(f"States a fact about identifiable {named}.")
    else:
        reasons.append("States a fact with a concrete subject.")
    if evaluative:
        reasons.append(f"Contains subjective wording ('{evaluative[0]}'); only the factual part can be checked.")
    if vague:
        reasons.append(f"Part of the statement refers to '{vague[0]}' without saying who; check the context.")
    return "verifiable", True, reasons, entities


def extract(text: str) -> list[dict]:
    claims = []
    for start, end, sent in _clauses(text):
        category, specific, reasons, entities = classify(sent)
        claims.append({
            "position": len(claims), "text": text[start:end], "start": start, "end": end,
            "category": category, "specific": specific, "reasons": reasons, "entities": entities,
        })
        if len(claims) == settings.max_claims_per_run:
            break
    return claims
