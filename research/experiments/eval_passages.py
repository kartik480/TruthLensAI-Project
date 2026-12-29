"""Score the app's saved readings of evidence passages, and its saved claim outcomes, against human-reviewed labels.

Works offline on the evaluation of 28 December: no searches, no models, and the database is opened read-only.
Results describe a development set. They are not an independent test.

    python research/experiments/eval_passages.py --replay
    python research/experiments/eval_passages.py --release research/releases/passages-v1.0.0 --out research/results/passages_v1.json
    python research/experiments/eval_passages.py --release research/releases/claims-v1.0.0 --out research/results/claims_v1.json
    python research/experiments/eval_passages.py --self-test
"""

import argparse
import json
import random
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path

RESEARCH = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RESEARCH / "review"), str(RESEARCH / "experiments"), str(RESEARCH.parent / "backend")]
import eval_claims  # noqa: E402
import review  # noqa: E402

SAVED_ANSWERS = RESEARCH / "results" / "claim_eval_provisional.json"
READ = {"supports": "support", "contradicts": "contradiction"}  # every other reading keeps the passage out of the outcome


def replay(path: Path) -> list[str]:
    """Claims whose stored outcome today's rules no longer give from the stored passages."""
    from app.services.claims import reason

    db = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro&immutable=1", uri=True)
    try:
        different = []
        claims = db.execute("SELECT c.id, c.text, c.category, c.reasons, c.entities, a.outcome, a.provider_status FROM claims c JOIN claim_assessments a ON a.claim_id = c.id").fetchall()
        for claim_id, text, category, reasons, entities, outcome, status in claims:
            rows = db.execute("SELECT e.id, e.relation, json_extract(s.quality, '$.tier'), e.independence_group FROM claim_evidence e "
                              "JOIN claim_sources s ON s.id = e.source_id WHERE e.claim_id = ?", (claim_id,)).fetchall()
            evidence = [{"ref": f"E{n}", "id": i, "relation": r, "tier": t, "group": g} for n, (i, r, t, g) in enumerate(rows, 1)]
            found = reason.assess({"category": category, "reasons": json.loads(reasons), "entities": json.loads(entities)}, evidence, json.loads(status))
            if found["outcome"] != outcome:
                different.append(text)
        print(f"{len(claims) - len(different)} of {len(claims)} stored outcomes reproduced")
        return different
    finally:
        db.close()


def gold(label: str, indirect_counts: bool) -> str | None:
    how, _, side = label.partition("_")
    return side if side and (how == "direct" or indirect_counts) else None


def rates(rows: list[dict], indirect_counts: bool) -> dict:
    """rows: claim, label (human), read (support, contradiction or None), weight."""
    pairs = [(gold(r["label"], indirect_counts), r["read"], r["weight"]) for r in rows]
    total = lambda test: sum(w for g, p, w in pairs if test(g, p))  # noqa: E731
    share = lambda part, whole: part / whole if whole else None  # noqa: E731
    out = {
        "relevance_precision": share(total(lambda g, p: g and p), total(lambda g, p: p)),
        "relevance_recall": share(total(lambda g, p: g and p), total(lambda g, p: g)),
        "kept_out_when_not_evidence": share(total(lambda g, p: not g and not p), total(lambda g, p: not g)),
    }
    for side in ("support", "contradiction"):
        hit, said, true = total(lambda g, p: g == p == side), total(lambda g, p: p == side), total(lambda g, p: g == side)
        out |= {f"{side}_precision": share(hit, said), f"{side}_recall": share(hit, true), f"{side}_f1": share(2 * hit, said + true),
                f"false_{side}_rate": share(said - hit, total(lambda g, p: g != side))}
    return out


def with_ranges(rows: list[dict], indirect_counts: bool, rounds: int = 1000) -> dict:
    """95% ranges from resampling whole claims, because passages found for one claim are not independent."""
    by_claim = defaultdict(list)
    for r in rows:
        by_claim[r["claim"]].append(r)
    groups, rng, samples = list(by_claim.values()), random.Random(review.SEED), defaultdict(list)
    for _ in range(rounds):
        for k, v in rates([r for g in rng.choices(groups, k=len(groups)) for r in g], indirect_counts).items():
            if v is not None:
                samples[k].append(v)
    out = {}
    for k, v in rates(rows, indirect_counts).items():
        s = sorted(samples[k])
        out[k] = {"value": None if v is None else round(v, 4), "range_95": [round(s[int(len(s) * q)], 4) for q in (0.025, 0.975)] if v is not None else None}
    return out


def score_passages(labels: list[dict], groups: dict[str, list[dict]]) -> dict:
    """The sampled passages stand for every qualifying passage that the app did not use."""
    label = {r["id"].removeprefix("passage-"): r["label"] for r in labels}
    sampled = [r for r in groups["sampled"] if r["id"] in label]
    weight = len(groups["neutral"]) / len(sampled) if sampled else 0
    rows = [{"claim": r["claim"], "label": label[r["id"]], "read": READ.get(r["relation"]), "weight": w}
            for part, w in ((groups["used"], 1), (sampled, weight)) for r in part if r["id"] in label]
    if not rows:
        raise review.Refused("no labelled passage matches the saved evaluation")
    table = defaultdict(Counter)
    for r in rows:
        table[r["label"]][r["read"] or "not used"] += 1
    return {
        "passages": len(rows), "claims": len({r["claim"] for r in rows}), "weight_of_each_sampled_passage": round(weight, 4),
        "human_label_by_app_reading": {k: dict(v) for k, v in sorted(table.items())},
        "indirect_counts_as_evidence": with_ranges(rows, True), "only_direct_counts_as_evidence": with_ranges(rows, False),
    }


def score_claims(labels: list[dict], saved: dict) -> dict:
    answers = {r["claim"]: r for r in saved["rows"]}
    if missing := [r["claim"] for r in labels if r["claim"] not in answers]:
        raise review.Refused(f"no saved answer for: {missing}")
    rows = [{"claim": r["claim"], "expected": r["label"], "human_checked": "yes"} for r in labels]
    changed = [{"claim": r["claim"], "ai_drafted": answers[r["claim"]]["expected"], "human": r["label"]} for r in labels if answers[r["claim"]]["expected"] != r["label"]]
    return {**eval_claims.score(rows, [answers[r["claim"]] for r in labels]), "labels_changed_by_people": changed, "before_review_provisional_accuracy": saved["summary"]["accuracy"]}


def self_test():
    row = lambda claim, label, read, weight=1: {"claim": claim, "label": label, "read": read, "weight": weight}  # noqa: E731
    rows = [
        row("A", "direct_support", "support"), row("A", "indirect_support", "support"), row("B", "unrelated", "contradiction"),
        row("B", "direct_contradiction", "support"), row("C", "insufficient", None, 3), row("C", "direct_support", None, 3),
    ]
    r = rates(rows, True)  # 4 passages used, 3 of them evidence; evidence weighs 1 + 1 + 1 + 3
    assert (r["relevance_precision"], r["relevance_recall"], r["kept_out_when_not_evidence"]) == (3 / 4, 3 / 6, 3 / 4), r
    assert (r["support_precision"], r["support_recall"], r["support_f1"]) == (2 / 3, 2 / 5, 4 / 8), r
    assert (r["contradiction_precision"], r["contradiction_recall"], r["false_support_rate"], r["false_contradiction_rate"]) == (0, 0, 1 / 5, 1 / 9), r
    assert rates(rows, False)["relevance_precision"] == 2 / 4
    assert set(rates([], True).values()) == {None}
    ranged = with_ranges(rows, True, 200)
    assert ranged == with_ranges(rows, True, 200) and ranged["relevance_recall"]["range_95"][0] <= 0.5 <= ranged["relevance_recall"]["range_95"][1]
    saved = [{"id": str(n), "claim": f"C{n}", "relation": rel} for n, rel in enumerate(("supports", "context", "unrelated", "context"))]
    groups = {"used": saved[:1], "neutral": saved[1:], "sampled": saved[1:3]}
    found = score_passages([{"id": "passage-0", "label": "direct_support"}, {"id": "passage-1", "label": "unrelated"}], groups)
    assert (found["passages"], found["weight_of_each_sampled_passage"]) == (2, 3)  # an excluded sample raises the weight of the rest
    done = {"category": "verifiable", "research_complete": True, "provider_status": {"web": "ok"}}
    kept = {"summary": {"accuracy": 1.0}, "rows": [{"claim": "A", "expected": "supported", "predicted": "supported", **done}, {"claim": "B", "expected": "contradicted", "predicted": "mixed", **done}]}
    s = score_claims([{"claim": "A", "label": "supported"}, {"claim": "B", "label": "mixed"}], kept)
    assert s["accuracy"] == 1 and s["per_label"]["mixed"]["f1"] == 1 and [c["claim"] for c in s["labels_changed_by_people"]] == ["B"]
    print("self-test passed")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--replay", action="store_true", help="check that today's rules give the stored outcomes")
    parser.add_argument("--release", type=Path, help="folder made by review.py release")
    parser.add_argument("--out", type=Path, help="new results file")
    parser.add_argument("--self-test", action="store_true")
    a = parser.parse_args()
    if a.self_test:
        return self_test()
    if not a.replay and not a.release:
        return parser.print_help()
    path, expected = review.SOURCES["passages"]
    try:
        if not path.is_file() or review.file_hash(path) != expected:
            raise review.Refused("the saved evaluation database is missing or has changed")
        if a.release and (not a.out or a.out.exists()):
            raise review.Refused("name a new results file with --out")
        if different := replay(path):
            raise review.Refused(f"today's rules give other outcomes for: {different}")
        if not a.release:
            return
        manifest, body = review.read_release(a.release)
        if manifest["dataset"] == "claims":
            scores = score_claims(body["labels"], json.loads(SAVED_ANSWERS.read_text(encoding="utf-8")))
        else:
            scores = score_passages(body["labels"], review.passage_groups(review._passage_rows(path)))
    except review.Refused as exc:
        raise SystemExit(f"Refused: {exc}")
    result = {"labels": f"{manifest['dataset']} {manifest['version']}", "review_level": manifest["review_level"], "use": manifest["use"], "labels_sha256": manifest["labels_sha256"], **scores}
    eval_claims.save(a.out, result)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
