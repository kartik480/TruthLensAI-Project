"""M12 experiment: read saved evidence passages more strictly and compare the claim outcomes with the app's. Never used by the app.

    python claim_reasoning.py --saved --out ..\\results\\claim_reasoning_m12.json [--passages <private folder>]
    python claim_reasoning.py --cases
    python claim_reasoning.py --cpu-cost

--saved replays the 50 claims of 28 December. The database is opened read-only and nothing is searched. Their labels were drafted by an AI
and were known while this was written, so the result is a diagnosis and not a measure of accuracy.
--cases reads invented passages whose meaning is known because they were written for it (claim_reasoning_cases.json).
--passages writes how each saved passage was read. Keep that file out of Git until the M11 reviewers have finished.
"""

import argparse
import json
import re
import sqlite3
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

RESEARCH = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RESEARCH / "review"), str(RESEARCH / "experiments"), str(RESEARCH.parent / "backend")]

from app.models.text import nlp  # noqa: E402
from app.services.claims import pipeline, reason, sources  # noqa: E402

CASES = Path(__file__).with_name("claim_reasoning_cases.json")
SAVED_ANSWERS = RESEARCH / "results" / "claim_eval_provisional.json"
STANCE = pipeline.STANCE_THRESHOLD  # the app's cut-off, not tuned here
# Chosen by hand before the first run and not adjusted afterwards. docs/M12_CLAIM_REASONING.md lists the faults that were repaired between runs.
SAME_TOPIC, NEAR_COPY, CLEAR_MAJORITY = 0.6, 0.6, 3
CHECKS = {
    "sentences": "Headings, fragments and questions are not evidence",
    "close_reading": "The whole passage and a sentence in it have to agree; a sentence alone is only context",
    "subject_event": "The sentence has to be about the claim's subject and event",
    "facts": "Support has to repeat the claim's years and numbers",
    "one_time": "A similar event elsewhere cannot refute 'a farmer in X did Y'",
    "one_voice": "A publisher found on both sides counts for neither",
    "copies": "Sources are joined for copied text, not for saying the same thing",
    "minority": "One weaker group cannot turn clear agreement into 'mixed'",
}
ALL = frozenset(CHECKS)
SIDES = {"direct_support": "supports", "direct_contradiction": "contradicts"}
NUMBERS = {w: str(n) for n, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve".split())}
NAMES = ((r"\b(second world war|world war (two|2)|ww ?(ii|2))\b", "World War II"), (r"\b(first world war|world war (one|1)|ww ?(i|1))\b", "World War I"))
ROMAN = {"i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x"}
MONTHS = set("january february march april may june july august september october november december".split())


# --- reading one passage ----------------------------------------------------------------------------------------------


def _lemmas(tokens) -> set[str]:
    words = {t.lemma_.lower() for t in tokens if t.is_alpha and not t.is_stop and len(t) > 1}
    return words | ({"i"} if any(t.text == "I" and t.i and t.nbor(-1).text == "War" for t in tokens) else set())  # "I" is a stop word


def _plain(text: str) -> str:
    for pattern, name in NAMES:
        text = re.sub(pattern, name, text, flags=re.I)
    return text


def _numbers(text: str) -> set[str]:
    found = {n.replace(",", "").rstrip(".") for n in re.findall(r"\d[\d,]*(?:\.\d+)?", text)}
    return found | {NUMBERS[w] for w in re.findall(r"[a-z]+", text.lower()) if w in NUMBERS and w not in ("zero", "one")}


def understand(claim: str) -> dict:
    """What a sentence must be about to speak to this claim."""
    doc = nlp.parse(_plain(claim))
    head = next((t for t in doc if t.dep_ in ("nsubj", "nsubjpass")), None)
    subject = [t for t in head.subtree] if head is not None else []
    indefinite = any(t.lower_ in ("a", "an", "some") and t.head == head for t in subject)
    past = any(t.tag_ == "VBD" for t in doc)
    person = bool(head is not None and head.ent_type_ == "PERSON")
    names = {frozenset(_lemmas(e)) for e in doc.ents if e.label_ in ("GPE", "LOC", "FAC", "NORP", "ORG", "PERSON", "EVENT") and not (set(e) & set(subject))}
    rest = [t for t in doc if t not in subject and not t.ent_type_ and not t.like_num and t.lower_ not in MONTHS]
    # "the capital of", "the first", "the largest": only one can hold it, so naming another holder refutes the claim.
    exclusive = any(t.dep_ in ("attr", "pobj", "dobj", "nsubj") and t not in subject and any(c.lower_ == "the" for c in t.children) for t in doc)
    return {
        "text": claim, "called": {t.lemma_.lower() for t in subject if t.pos_ == "PROPN" and not t.is_stop and t.is_alpha and t.dep_ == "compound"} if not person else set(), "subject": {head.lemma_.lower()} if person else _lemmas(subject), "event": _lemmas(rest), "names": {n for n in names if n}, "numbers": _numbers(claim),
        "years": set(re.findall(r"\b(1\d{3}|20\d\d)\b", claim)), "one_time": indefinite and past, "exclusive": exclusive,
    }


def factual(sentence) -> bool:
    """A statement with a subject and a verb. Headings, captions, menus and questions are not."""
    words = [t for t in sentence if t.is_alpha]
    if len(words) < 4 or sentence.text.strip().endswith("?"):
        return False
    ends = sentence.text.strip()[-1:] in ".!\"”"
    verb = any(t.pos_ in ("VERB", "AUX") and t.tag_ in ("VBD", "VBZ", "VBP", "MD") for t in sentence) and any(t.dep_ in ("nsubj", "nsubjpass", "expl") for t in sentence)
    capitals = sum(t.text[0].isupper() for t in words) / len(words)
    # The small model tags some verbs as nouns ("exports"), so a full stop also counts.
    return ends or verb and capitals <= 0.6


def split(excerpt: str) -> list[dict]:
    out = []
    for line in filter(str.strip, _plain(excerpt).split("\n")):
        for s in nlp.parse(line.strip()).sents:
            if any(t.is_alpha for t in s):
                out.append({"text": s.text.strip(), "factual": factual(s), "words": _lemmas(s), "numbers": _numbers(s.text), "years": set(re.findall(r"\b(1\d{3}|20\d\d)\b", s.text))})
    return out


def _about(words: set[str], wanted: set[str]) -> bool:
    if not wanted:
        return True
    if any(w in ROMAN for w in wanted) and not (wanted & ROMAN) <= words:
        return False  # World War I is not World War II
    return len(words & wanted) * 2 >= len(wanted)


def read(claim: dict, row: dict, on: frozenset = ALL) -> tuple[str, str]:
    """(relation, reason). row: relation and scores as saved by the app, title, and sentences with their own scores."""
    old, scores = row["relation"], row["scores"]
    if row["source_type"] == "fact_check":  # judged by the published rating, not by the text
        return {"supports": "direct_support", "contradicts": "direct_contradiction", "context": "insufficient"}.get(old, "unrelated"), "Fact-checker's rating"
    if old == "unrelated" or scores is None:
        return "unrelated", "Low similarity to the claim"
    usable = [s for s in row["sentences"] if s["factual"] or "sentences" not in on]
    if not usable:
        return "insufficient", "Only headings, fragments or questions"
    whole = {"supports": "support", "contradicts": "contradiction"}.get(old)
    passage_words = set().union(*(s["words"] for s in row["sentences"]))
    everything = passage_words | row["title_words"]
    if "close_reading" not in on:
        found = [(max(scores["entailment"], scores["contradiction"]), whole, {"text": "", "words": passage_words, "numbers": set().union(*(s["numbers"] for s in usable)),
                  "years": set().union(*(s["years"] for s in usable)), "topic": max(s["topic"] for s in usable)})] if whole else []
    else:
        found = [(s[k], side, s) for s in usable for k, side in (("entailment", "support"), ("contradiction", "contradiction")) if s[k] >= STANCE]
        if whole and not found:  # a fact spread over several sentences
            found = [(max(scores["entailment"], scores["contradiction"]), whole, {"words": passage_words, "numbers": set().union(*(s["numbers"] for s in usable)),
                      "years": set().union(*(s["years"] for s in usable)), "topic": max(s["topic"] for s in usable)})]
    if not found:
        return ("insufficient", "Neither supports nor contradicts") if _about(everything, claim["subject"]) else ("unrelated", "Different subject")
    best = []
    for score, side, s in found:
        direct, why = _direct(claim, side, s, everything, on)
        if direct and side == "support" and old != "supports" and pipeline.QUOTED.search(row["excerpt"]):
            direct, why = False, "Quotes a claim that the page discusses"  # the app's own safeguard
        if direct and side == "support" and row["tier"] == "fact_checker":
            direct, why = False, "Fact-checkers count only through a rating"
        if direct and "close_reading" in on and side != whole:
            direct, why = False, "One sentence says it, but the passage as a whole does not"
        best.append((direct, score, side, why))
    direct, _, side, why = max(best, key=lambda b: b[:2])
    if why == "Different subject":
        return "unrelated", why
    return f"{'direct' if direct else 'contextual'}_{side}", why


def _direct(claim: dict, side: str, s: dict, everything: set[str], on: frozenset) -> tuple[bool, str]:
    if "subject_event" in on:
        other_holder = side == "contradiction" and claim["exclusive"] and all(_about(s["words"], n) for n in claim["names"])
        if not (_about(s["words"], claim["subject"]) and claim["called"] <= s["words"]) and not other_holder:
            return False, "Subject named only elsewhere on the page" if _about(everything, claim["subject"]) and claim["called"] <= everything else "Different subject"
        if claim["event"] and not claim["event"] & s["words"] and s["topic"] < SAME_TOPIC:
            return False, "Same subject, other event"
    if "one_time" in on and side == "contradiction" and claim["one_time"]:
        return False, "A similar event does not refute this one"
    if "facts" in on and side == "support" and (gone := claim["numbers"] - s["numbers"]):
        return False, "Other year" if gone & claim["years"] and s["years"] else f"Does not state {', '.join(sorted(gone))}"
    if side == "contradiction" and claim["years"] and s["years"] and not claim["years"] & s["years"]:
        return True, "Same event, other year"
    return True, "States it directly" if side == "support" else "States the opposite"


# --- one claim --------------------------------------------------------------------------------------------------------


def _shingles(text: str) -> set[str]:
    """Runs of five words. Runs of letters made any two texts about one subject look copied."""
    words = re.findall(r"\w+", text.lower())
    return {" ".join(words[i : i + 5]) for i in range(len(words) - 4)}


def group(rows: list[dict]) -> list[str]:
    """The app joins passages with similar meaning, which merges separate sources that state one short fact. This joins copied wording only."""
    parent, marks = list(range(len(rows))), [_shingles(r["excerpt"]) for r in rows]

    def find(i):
        while parent[i] != i:
            i = parent[i]
        return i

    for i, a in enumerate(rows):
        for j, b in enumerate(rows[:i]):
            title = re.findall(r"[a-z0-9]+", a["title"].lower()) == re.findall(r"[a-z0-9]+", b["title"].lower()) and len(a["title"]) >= 20
            wire = set(pipeline.WIRE.findall(a["excerpt"])) & (set(pipeline.WIRE.findall(b["excerpt"])) | pipeline.WIRE_DOMAINS.get(b["domain"], set()))
            if a["domain"] == b["domain"] or title or wire or marks[i] and marks[j] and len(marks[i] & marks[j]) >= NEAR_COPY * min(len(marks[i]), len(marks[j])):
                parent[find(i)] = find(j)
    return [f"g{find(i)}" for i in range(len(rows))]


def decide(claim: dict, rows: list[dict], status: dict, on: frozenset = ALL) -> dict:
    """claim: category, reasons, entities and `meaning` from understand(). The outcome rules are the app's, except where a check says otherwise."""
    if claim["category"] != "verifiable":
        return {"outcome": "not_verifiable", "explanation": "Not a checkable fact, so it was not researched.", "state": "not_researched", "rows": []}
    groups = group(rows) if "copies" in on else [r["group"] for r in rows]
    read_rows = [{**r, "new": (new := read(claim["meaning"], r, on))[0], "why": new[1], "group": g} for r, g in zip(rows, groups)]
    voices = defaultdict(set)
    for r in read_rows:
        if r["new"] in SIDES and r["tier"] in reason.QUALIFYING:
            voices[r["domain"]].add(r["new"])
    evidence = []
    for n, r in enumerate(read_rows, 1):
        r["ref"], split_voice = f"E{n}", len(voices[r["domain"]]) > 1 and "one_voice" in on and r["new"] in SIDES
        if split_voice:
            r["why"] = "Its publisher was read both ways, so it counts for neither side"
        relation = "context" if split_voice else SIDES.get(r["new"], "unrelated" if r["new"] == "unrelated" else "context")
        evidence.append({"ref": r["ref"], "id": r["ref"], "relation": relation, "tier": r["tier"], "group": r["group"]})
    found = reason.assess(claim, evidence, status)
    outcome = found["outcome"]
    side = {k: reason._side([e for e in evidence if e["relation"] == k]) for k in ("supports", "contradicts")}
    if outcome == "mixed" and "minority" in on:
        for many, few, name in (("supports", "contradicts", "supported"), ("contradicts", "supports", "contradicted")):
            if side[many]["enough"] and not side[few]["enough"] and side[many]["groups"] >= CLEAR_MAJORITY * side[few]["groups"]:
                outcome = name
    return {"outcome": outcome, "state": _state(outcome, side, evidence, status), "explanation": _explain(outcome, read_rows, evidence, status), "rows": read_rows}


def _state(outcome: str, side: dict, evidence: list[dict], status: dict) -> str:
    """Why nothing was decided. The app calls all of these 'inconclusive'."""
    if any(s == "timeout" or s.startswith("error") for s in status.values()):
        return "research_incomplete"
    if outcome != "inconclusive":
        return "decided_with_dissent" if side["supports"]["groups"] and side["contradicts"]["groups"] and outcome != "mixed" else "decided" if outcome != "mixed" else "sources_disagree"
    if side["supports"]["groups"] and side["contradicts"]["groups"]:
        return "thin_and_divided"
    if side["supports"]["groups"] or side["contradicts"]["groups"]:
        return "thin"
    return "background_only" if any(e["relation"] == "context" for e in evidence) else "nothing_found"


def _explain(outcome: str, rows: list[dict], evidence: list[dict], status: dict) -> str:
    counted = {k: [e["ref"] for e in evidence if e["relation"] == k and e["tier"] in reason.QUALIFYING] for k in ("supports", "contradicts")}
    text = [f"Outcome: {outcome}."] + [f"{'Support' if k == 'supports' else 'Contradiction'}: {', '.join(v) or 'none'}." for k, v in counted.items()]
    set_aside = Counter(r["why"] for r in rows if r["ref"] not in counted["supports"] + counted["contradicts"])
    text += [f"Not counted: {'; '.join(f'{n} x {why}' for why, n in set_aside.most_common())}."] if set_aside else []
    if not any(counted.values()):
        text.append("Finding no direct evidence is not evidence that the claim is false.")
    if failed := [p for p, s in status.items() if s == "timeout" or s.startswith("error")]:
        text.append(f"Research is incomplete: {', '.join(failed)}.")
    return " ".join(text)


# --- models and saved data --------------------------------------------------------------------------------------------


def prepare(claims: list[dict], gpu: bool = True, cache: Path | None = None) -> tuple[int, float]:
    """Adds sentences and their scores to every row. Returns how many sentences were read by the stance model, and the seconds."""
    pairs, where = [], []
    for c in claims:
        c["meaning"] = understand(c["text"])
        for r in c["rows"]:
            r["sentences"], r["title_words"] = split(r["excerpt"]), _lemmas(nlp.parse(_plain(r["title"])))
            if r["scores"] is not None and r["source_type"] != "fact_check":
                for s in r["sentences"]:
                    pairs.append((s["text"], c["text"]))
                    where.append(s)
    unique = list(dict.fromkeys(pairs))
    started = time.perf_counter()
    if cache and cache.is_file():
        scores = {(p, h): s for p, h, s in json.loads(cache.read_text(encoding="utf-8"))}
    else:
        scores = {}
    new = [p for p in unique if p not in scores]
    scores |= dict(zip(new, _stance(new) if gpu else nlp.nli(new)))
    if cache and new:
        cache.write_text(json.dumps([[*p, s] for p, s in scores.items()]), encoding="utf-8")
    texts = list(dict.fromkeys(t for p in unique for t in p))
    vectors = dict(zip(texts, nlp.embed(texts))) if texts else {}
    for p, s in zip(pairs, where):
        s |= {"entailment": scores[p]["entailment"], "contradiction": scores[p]["contradiction"], "topic": float(vectors[p[0]] @ vectors[p[1]])}
    return len(unique), time.perf_counter() - started


def _stance(pairs: list[tuple[str, str]]) -> list[dict]:
    """The app's stance model, on the graphics card when there is one. The app itself always uses the processor."""
    import torch

    if not pairs or not torch.cuda.is_available():
        return nlp.nli(pairs)
    tokenizer, model = nlp._get("nli", nlp._nli)
    model.to("cuda")
    labels, order, out = {i: n.lower() for i, n in model.config.id2label.items()}, sorted(range(len(pairs)), key=lambda i: len(pairs[i][0])), {}
    with torch.inference_mode():
        for at in range(0, len(order), 32):
            part = order[at : at + 32]
            x = tokenizer([pairs[i][0] for i in part], [pairs[i][1] for i in part], truncation="only_first", max_length=512, padding=True, return_tensors="pt").to("cuda")
            for i, row in zip(part, model(**x).logits.softmax(-1).tolist()):
                out[i] = {labels[j]: round(p, 4) for j, p in enumerate(row)}
    model.to("cpu")
    return [out[i] for i in range(len(pairs))]


def saved_claims() -> list[dict]:
    import review

    path, expected = review.SOURCES["passages"]
    if not path.is_file() or review.file_hash(path) != expected:
        raise SystemExit("Refused: the saved evaluation database is missing or has changed")
    db = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro&immutable=1", uri=True)
    try:
        out = []
        for i, text, category, reasons, entities, outcome, status in db.execute(
                "SELECT c.id, c.text, c.category, c.reasons, c.entities, a.outcome, a.provider_status FROM claims c JOIN claim_assessments a ON a.claim_id = c.id").fetchall():
            rows = [dict(zip(("id", "excerpt", "relation", "scores", "group", "title", "url", "domain", "tier", "source_type"), r)) for r in db.execute(
                "SELECT e.id, e.excerpt, e.relation, e.scores, e.independence_group, s.title, s.url, s.domain, json_extract(s.quality, '$.tier'), s.source_type "
                "FROM claim_evidence e JOIN claim_sources s ON s.id = e.source_id WHERE e.claim_id = ? ORDER BY e.position", (i,))]
            for r in rows:
                r["scores"], r["domain"] = json.loads(r["scores"]) if r["scores"] else None, sources.registered_domain(r["domain"])
            out.append({"text": text, "category": category, "reasons": json.loads(reasons), "entities": json.loads(entities), "saved": outcome, "status": json.loads(status), "rows": rows})
        return out
    finally:
        db.close()


def tally(claims: list[dict], labels: dict[str, str], on: frozenset) -> dict:
    """Agreement with the AI-drafted labels, which nobody has checked."""
    got = {c["text"]: decide(c, c["rows"], c["status"], on)["outcome"] for c in claims}
    asked = [t for c in claims if (t := c["text"]) and c["category"] == "verifiable"]
    return {
        "agree_with_ai_labels": sum(got[t] == labels[t] for t in asked), "of": len(asked),
        "false_support": sum(got[t] == "supported" != labels[t] for t in asked), "false_contradiction": sum(got[t] == "contradicted" != labels[t] for t in asked),
        "mixed": sum(got[t] == "mixed" for t in asked), "inconclusive": sum(got[t] == "inconclusive" for t in asked),
        "changed": {t: [c["saved"], got[t], labels[t]] for c in claims if got[t := c["text"]] != c["saved"]},
    }


def saved(out: Path, passages: Path | None, cache: Path | None):
    claims, labels = saved_claims(), {r["claim"]: r["expected"] for r in json.loads(SAVED_ANSWERS.read_text(encoding="utf-8"))["rows"]}
    if wrong := [c["text"] for c in claims if decide_as_app(c) != c["saved"]]:
        raise SystemExit(f"Refused: the app's rules no longer reproduce {wrong}")
    sentences, _ = prepare(claims, cache=cache)
    steps, on = {"app": tally(claims, labels, frozenset())}, set()
    for name in CHECKS:
        on.add(name)
        steps[f"+ {name}"] = tally(claims, labels, frozenset(on))
    final = {c["text"]: decide(c, c["rows"], c["status"]) for c in claims}
    table = Counter((r["relation"], r["new"]) for f in final.values() for r in f["rows"])
    result = {
        "status": "exploratory diagnosis, not an accuracy measurement", "labels": "drafted by an AI, unchecked, and known during development",
        "passages": sum(len(c["rows"]) for c in claims), "sentences_read": sentences, "checks": CHECKS,
        "cut_offs": {"stance": STANCE, "same_topic": SAME_TOPIC, "near_copy": NEAR_COPY, "clear_majority": CLEAR_MAJORITY}, "models": nlp.CARD, "rules": reason.RULES_VERSION,
        "steps": steps, "without_one_check": {n: tally(claims, labels, ALL - {n}) for n in CHECKS},
        "app_reading_to_new_reading": {a: {b: n for (x, b), n in sorted(table.items()) if x == a} for a in ("supports", "contradicts", "context", "unrelated")},
        "states_of_inconclusive": Counter(f["state"] for f in final.values() if f["outcome"] == "inconclusive"),
        "claims": [{"claim": c["text"], "app": c["saved"], "experiment": final[c["text"]]["outcome"], "state": final[c["text"]]["state"], "ai_label": labels[c["text"]], "human_label": None} for c in claims],
    }
    with open(out, "x", encoding="utf-8") as f:
        json.dump(result, f, indent=1)
    if passages:
        passages.mkdir(parents=True, exist_ok=True)
        rows = [{"claim": t, "id": r["id"], "app": r["relation"], "new": r["new"], "why": r["why"], "tier": r["tier"], "domain": r["domain"], "excerpt": r["excerpt"]} for t, f in final.items() for r in f["rows"]]
        (passages / "passages.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
    for name, t in steps.items():
        print(name, {k: v for k, v in t.items() if k != "changed"})
    print(json.dumps(steps["+ minority"]["changed"], indent=0))
    print({n: t["agree_with_ai_labels"] for n, t in result["without_one_check"].items()}, result["app_reading_to_new_reading"], result["states_of_inconclusive"], sep="\n")


def decide_as_app(c: dict) -> str:
    return reason.assess(c, [{"ref": "", "id": r["id"], "relation": r["relation"], "tier": r["tier"], "group": r["group"]} for r in c["rows"]], c["status"])["outcome"]


# --- invented cases ---------------------------------------------------------------------------------------------------


def as_app(claim: str, excerpt: str, scores: dict) -> str:
    from app.services.claims.research import Hit

    return pipeline._relation(Hit(provider="web", url="https://news.example/a", title="", publisher=None, published_at=None, date_kind=None, passages=[excerpt], source_type="web"), 1.0, scores, excerpt)


def cases():
    data = json.loads(CASES.read_text(encoding="utf-8"))["cases"]
    whole = nlp.nli([(c["passage"], c["claim"]) for c in data])
    claims = [{"text": c["claim"], "rows": [{"excerpt": c["passage"], "relation": as_app(c["claim"], c["passage"], s), "scores": s, "title": c.get("title", ""), "source_type": "web", "tier": "established_news"}]} for c, s in zip(data, whole)]
    prepare(claims, gpu=False)
    counts, right = {"direct_support": "supports", "direct_contradiction": "contradicts"}, Counter()
    for c, x in zip(data, claims):
        row = x["rows"][0]
        new, why = read(x["meaning"], row)
        want = counts.get(c["relation"])
        app_side, new_side = row["relation"] if row["relation"] in counts.values() else None, counts.get(new)
        right["app"] += app_side == want
        right["experiment"] += new_side == want
        right["exact"] += new == c["relation"]
        for name, said in (("app", app_side), ("experiment", new_side)):
            right[f"{name} counted"] += bool(said)
            right[f"{name} rightly counted"] += bool(said and want)
        right["evidence"] += bool(want)
        print(f"{c['kind']:28} wanted {c['relation']:24} app {row['relation']:12}{'ok ' if app_side == want else 'BAD'} new {new:24}{'ok ' if new_side == want else 'BAD'} {why}")
    print(f"Right side or rightly kept out: app {right['app']} of {len(data)}, experiment {right['experiment']} of {len(data)}. Exact kind: {right['exact']} of {len(data)}")
    for name in ("app", "experiment"):
        hit = right[f"{name} rightly counted"]
        print(f"{name}: {hit} of the {right[f'{name} counted']} passages it counted are evidence (precision), and it counted {hit} of the {right['evidence']} that are (recall)")


def cpu_cost():
    """Reads a few claims on the processor, as the app would."""
    import os
    import subprocess

    def memory() -> int:
        line = subprocess.run(["tasklist", "/FI", f"PID eq {os.getpid()}", "/FO", "CSV", "/NH"], capture_output=True, text=True).stdout
        return int(re.sub(r"\D", "", line.split('","')[-1])) // 1024

    claims = [c for c in saved_claims() if c["rows"]][::9]
    nlp.nli([("Warm up.", "Warm up.")]), nlp.embed(["Warm up."]), nlp.parse("Warm up.")
    started = time.perf_counter()
    whole = [(r["excerpt"], c["text"]) for c in claims for r in c["rows"] if r["scores"] is not None]
    nlp.nli(whole)
    app, before = time.perf_counter() - started, memory()
    started = time.perf_counter()
    n, _ = prepare(claims, gpu=False)
    for c in claims:
        decide(c, c["rows"], c["status"])
    extra = time.perf_counter() - started
    print(f"{len(claims)} claims: the app's stance step {app / len(claims):.1f} s per claim ({len(whole)} passages); experiment adds {extra / len(claims):.1f} s per claim ({n} sentences); "
          f"working memory {before} MB after the app's step, {memory()} MB after the experiment, no new model")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--saved", action="store_true")
    p.add_argument("--out", type=Path)
    p.add_argument("--passages", type=Path)
    p.add_argument("--cache", type=Path, help="keeps sentence scores between runs")
    p.add_argument("--cases", action="store_true")
    p.add_argument("--cpu-cost", action="store_true")
    a = p.parse_args()
    if a.saved:
        if not a.out or a.out.exists():
            p.error("name a new results file with --out; earlier results are never overwritten")
        return saved(a.out, a.passages, a.cache)
    return cases() if a.cases else cpu_cost() if a.cpu_cost else p.print_help()


if __name__ == "__main__":
    main()
