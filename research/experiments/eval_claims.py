"""Run research/claim_eval.csv through the TruthLens claim API and score the outcomes.

Each CSV row is one sentence, so the first extracted claim's outcome is the prediction.
Rows whose research is incomplete (a provider failed or timed out) are counted apart, not scored.
It refuses to run until the reviewed file passes validate() and all three providers are enabled with keys.
The results file is saved after every claim and says "partial" until every claim has complete research; a partial run
exits with an error. It stops after 2 API errors in a row and never overwrites an earlier results file.
--resume keeps the finished claims of a partial file and researches only the rest. It writes to a new --out file, so
the partial file stays as the backup.
--provisional scores against labels only an AI has checked (claim_eval.ai_checked.csv). Its results are marked
"ai_checked", need "provisional" in the file name, and must not be presented as human-validated.
Scoring is deterministic, but live search results change over time: the saved file keeps the date, versions and every
prediction so a score can be recomputed and explained.

Costs: every verifiable row runs real research. With Tavily configured that is 2 searches per row
(about 84 for this file). Check the labels with research/claim_review.html first.

    python research/experiments/eval_claims.py --api http://127.0.0.1:8010/api --out research/results/claim_eval.json
    python research/experiments/eval_claims.py --resume research/results/claim_eval.json --out research/results/claim_eval_2.json
    python research/experiments/eval_claims.py --provisional --out research/results/claim_eval_provisional.json
    python research/experiments/eval_claims.py --validate      # check the reviewed labels only, no server needed
    python research/experiments/eval_claims.py --self-test     # fake responses, no server needed
"""

import argparse
import csv
import hashlib
import json
import time
import urllib.request
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

OUTCOMES = ["supported", "contradicted", "mixed", "inconclusive", "not_verifiable"]
LABELS = ["supported", "contradicted", "inconclusive", "not_verifiable"]  # a reviewer may choose these; "mixed" is only ever predicted
CSV = Path(__file__).resolve().parents[1] / "claim_eval.csv"
ORIGINAL = CSV.with_name("claim_eval.original.csv")
AI_CHECKED = CSV.with_name("claim_eval.ai_checked.csv")
ORIGINAL_SHA256 = "8f98e1e2c1b68439211e04eaaf5c3be2e67e5ea128629cd86101671df8b0aa40"  # of the text with LF line ends


def read_rows(path: Path) -> list[dict]:
    return list(csv.DictReader(path.open(encoding="utf-8-sig", newline="")))


def validate(rows: list[dict], original: list[dict], provisional: bool = False) -> list[str]:
    """Every reason the reviewed labels may not be evaluated. The file has no ID column, so the claim text is the ID."""
    problems = []
    columns = list(original[0]) + ["ai_checked"] * provisional  # the extra column keeps the two kinds of file apart
    if not rows or list(rows[0]) != columns:
        return [f"columns are {list(rows[0]) if rows else 'missing'}, expected {columns}"]
    if len(rows) != len(original):
        problems.append(f"{len(rows)} rows, expected {len(original)}")
    claims, wanted = [r["claim"] for r in rows], [r["claim"] for r in original]
    problems += [f"duplicate claim: {c}" for c, n in Counter(claims).items() if n > 1]
    problems += [f"missing or reworded claim: {c}" for c in wanted if c not in claims]
    problems += [f"claim not in the original: {c}" for c in claims if c not in wanted]
    had_source = {r["claim"] for r in original if r["source_url"]}
    for line, r in enumerate(rows, 2):
        if provisional:
            if r["ai_checked"] != "yes" or r["human_checked"] != "no":
                problems.append(f"line {line}: a provisional row needs ai_checked yes and human_checked no")
        elif r["human_checked"] != "yes":
            problems.append(f"line {line}: not human-checked")
        if r["expected"] not in LABELS:
            problems.append(f"line {line}: label {r['expected']!r} is not allowed")
        if not r["source_url"] and (r["claim"] in had_source or r["expected"] in ("supported", "contradicted")):
            problems.append(f"line {line}: source_url is empty")
    return problems


def http_client(api: str):
    def call(method: str, path: str, body: dict | None = None) -> dict:
        data = json.dumps(body).encode() if body is not None else None
        request = urllib.request.Request(api.rstrip("/") + path, data=data, method=method, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=60) as response:
            return json.load(response)
    return call


def missing_providers(health: dict) -> list[str]:
    """Providers that would not run. Their absence would pass as complete research with flattering error rates."""
    return [name for name, state in health["research_providers"].items() if state != "enabled"]


def predict(text: str, call, poll_s: float = 5, timeout_s: float = 1800, sleep=time.sleep) -> dict:
    """Outcome, category and research status of the first claim extracted from text."""
    try:
        run = call("POST", "/claims", {"text": text})
        if not run["claims"]:
            return {"predicted": "not_verifiable", "category": "none", "research_complete": True, "provider_status": {}}
        category = run["claims"][0]["category"]
        if any(c["category"] == "verifiable" for c in run["claims"]):
            call("POST", f"/claim-runs/{run['id']}/research", {})
            deadline = time.monotonic() + timeout_s
            while (run := call("GET", f"/claim-runs/{run['id']}"))["status"] == "researching":
                if time.monotonic() > deadline:
                    raise TimeoutError("research did not finish")
                sleep(poll_s)
        assessment = call("GET", f"/claim-runs/{run['id']}/assessment")["claims"][0]["assessment"]
        return {"predicted": assessment["outcome"], "category": category, "research_complete": assessment["research_complete"], "provider_status": assessment["provider_status"], "run_id": run["id"], "config": run.get("config", {})}
    except (OSError, ValueError, LookupError, TypeError) as exc:  # one failed row must not lose the rows already paid for
        return {"predicted": "error", "category": "unknown", "research_complete": False, "provider_status": {"api": f"error: {exc}"}}


def finished(p: dict) -> bool:
    """A valid result: complete research, a known outcome, and no provider that failed or was skipped."""
    statuses = p["provider_status"].values()
    return (
        p["research_complete"] is True and p["predicted"] in OUTCOMES
        and all(s in ("ok", "no_results") for s in statuses) and (p["category"] != "verifiable" or bool(statuses))
    )


def score(rows: list[dict], predictions: list[dict]) -> dict:
    done = [(r, p) for r, p in zip(rows, predictions) if finished(p)]
    scored = [(r["expected"], p["predicted"], p["category"]) for r, p in done]
    not_supported = [p for e, p, _ in scored if e != "supported"]
    not_contradicted = [p for e, p, _ in scored if e != "contradicted"]

    def accuracy(group):
        return {"scored": len(group), "accuracy": sum(e == p for e, p, _ in group) / len(group) if group else None}

    def label_scores(label):
        hits = sum(e == p == label for e, p, _ in scored)
        predicted, expected = sum(p == label for _, p, _ in scored), sum(e == label for e, _, _ in scored)
        return {"precision": hits / predicted if predicted else None, "recall": hits / expected, "f1": 2 * hits / (predicted + expected), "support": expected}

    per_label = {k: label_scores(k) for k in OUTCOMES if any(e == k for e, _, _ in scored)}
    failures = Counter(
        f"{name} {status}" for p in predictions for name, status in p["provider_status"].items()
        if status == "timeout" or status.startswith("error")
    )
    return {
        "rows": len(rows),
        "labels_not_human_checked": sum(r.get("human_checked") != "yes" for r in rows),
        "incomplete": len(rows) - len(scored),
        "provider_failures": dict(failures),
        **accuracy(scored),
        # Share of claims that should NOT be supported which the system called supported (and likewise below).
        "false_supported_rate": not_supported.count("supported") / len(not_supported) if not_supported else None,
        "false_contradicted_rate": not_contradicted.count("contradicted") / len(not_contradicted) if not_contradicted else None,
        "false_supported": [r["claim"] for r, p in done if p["predicted"] == "supported" != r["expected"]],
        "false_contradicted": [r["claim"] for r, p in done if p["predicted"] == "contradicted" != r["expected"]],
        "per_label": per_label,
        "macro_f1": sum(s["f1"] for s in per_label.values()) / len(per_label) if per_label else None,
        "confusion": {e: dict(Counter(p for e2, p, _ in scored if e2 == e)) for e in OUTCOMES if any(e2 == e for e2, _, _ in scored)},
        "by_expected": {k: accuracy([x for x in scored if x[0] == k]) for k in OUTCOMES if any(x[0] == k for x in scored)},
        "by_category": {k: accuracy([x for x in scored if x[2] == k]) for k in sorted({x[2] for x in scored})},
    }


def fingerprint(rows: list[dict]) -> str:
    return hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()


def record(rows: list[dict], predictions: list[dict | None], resumed_from: dict | None = None) -> dict:
    """What the results file holds. predictions has one entry per row, None where the row was not reached."""
    reached = [(r, p) for r, p in zip(rows, predictions) if p]
    summary = score([r for r, _ in reached], [p for _, p in reached])
    rows_out = [{**r, **p} for r, p in reached]
    # Rules, models, thresholds and source lists are the same for every row; keep them once.
    configs = [r.pop("config", {}) for r in rows_out]
    return {
        "status": "complete" if len(reached) == len(rows) and not summary["incomplete"] else "partial",
        "label_review": "human_checked" if all(r.get("human_checked") == "yes" for r in rows) else "ai_checked: provisional, not human-verified",
        "claims_total": len(rows), "claims_attempted": len(reached),
        "dataset_sha256": fingerprint(rows), "resumed_from": resumed_from,
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
        "config": next((c for c in configs if "providers" in c), {}), "summary": summary, "rows": rows_out,
    }


def kept_predictions(prior: dict, rows: list[dict]) -> list[dict | None]:
    """The finished predictions of an earlier partial run, one entry per row. Raises ValueError if it cannot be trusted."""
    if prior["status"] != "partial":
        raise ValueError(f"its status is {prior['status']!r}, only a partial run can be resumed")
    if prior["dataset_sha256"] != fingerprint(rows):
        raise ValueError("it was made from a different dataset (claims, labels, sources or approvals differ)")
    saved = {r["claim"]: r for r in prior["rows"]}
    if len(saved) != len(prior["rows"]):
        raise ValueError(f"duplicate claims: {[c for c, n in Counter(r['claim'] for r in prior['rows']).items() if n > 1]}")
    by_claim = {r["claim"]: r for r in rows}
    if changed := [c for c, r in saved.items() if c not in by_claim or any(r[k] != v for k, v in by_claim[c].items())]:
        raise ValueError(f"rows that do not match the dataset: {changed}")
    fields = ("predicted", "category", "research_complete", "provider_status", "run_id")
    return [
        {**{k: saved[c][k] for k in fields if k in saved[c]}, "config": prior["config"]}
        if c in saved and finished(saved[c]) else None
        for c in by_claim
    ]


def save(path: Path, data: dict):
    """Replace the file in one step, so stopping mid-write cannot leave half a file."""
    part = path.with_name(path.name + ".tmp")
    part.write_text(json.dumps(data, indent=2), encoding="utf-8")
    part.replace(path)


def self_test():
    """Fake API: each claim text maps to the outcome the fake server returns."""
    fake = {
        "A": ("supported", True), "B": ("supported", True), "C": ("contradicted", True),
        "D": ("supported", True), "E": ("inconclusive", False), "F": ("not_verifiable", True),
    }
    runs, polls = {}, []

    def call(method, path, body=None):
        if path == "/claims":
            if body["text"] == "G":
                raise ConnectionResetError("dropped")
            outcome, complete = fake[body["text"]]
            run_id = f"r{len(runs)}"
            runs[run_id] = {"outcome": outcome, "complete": complete, "polled": 0}
            category = "opinion" if outcome == "not_verifiable" else "verifiable"
            return {"id": run_id, "claims": [{"category": category}]}
        run_id = path.split("/")[2]
        run = runs[run_id]
        if path.endswith("/research"):
            return {"status": "researching"}
        if path.endswith("/assessment"):
            return {"claims": [{"assessment": {"outcome": run["outcome"], "research_complete": run["complete"],
                                               "provider_status": {"web": "ok" if run["complete"] else "timeout"}}}]}
        run["polled"] += 1  # researching once, then done
        polls.append(run_id)
        return {"id": run_id, "status": "researching" if run["polled"] == 1 else "completed"}

    rows = [
        {"claim": "A", "expected": "supported"},      # correct
        {"claim": "B", "expected": "contradicted"},   # false supported
        {"claim": "C", "expected": "contradicted"},   # correct
        {"claim": "D", "expected": "inconclusive"},   # false supported
        {"claim": "E", "expected": "supported"},      # incomplete: not scored
        {"claim": "F", "expected": "not_verifiable"}, # correct, never researched
        {"claim": "G", "expected": "supported"},      # API error: incomplete, the run goes on
    ]
    result = score(rows, [predict(r["claim"], call, sleep=lambda s: None) for r in rows])
    assert (result["rows"], result["scored"], result["incomplete"]) == (7, 5, 2), result
    assert result["provider_failures"] == {"web timeout": 1, "api error: dropped": 1}, result
    assert result["by_category"] == {"opinion": {"scored": 1, "accuracy": 1.0}, "verifiable": {"scored": 4, "accuracy": 0.5}}, result
    assert result["by_expected"]["contradicted"] == {"scored": 2, "accuracy": 0.5}, result
    assert missing_providers({"research_providers": {"wikipedia": "enabled", "web": "not_configured", "fact_check": "disabled"}}) == ["web", "fact_check"]
    assert result["accuracy"] == 3 / 5, result
    assert result["false_supported_rate"] == 2 / 4, result  # B and D among the 4 scored non-supported rows
    assert result["false_contradicted_rate"] == 0 / 3, result
    assert result["confusion"]["contradicted"] == {"supported": 1, "contradicted": 1}, result
    assert "r5" not in polls  # opinions are not researched
    assert result["false_supported"] == ["B", "D"] and result["false_contradicted"] == [], result
    assert result["per_label"]["supported"] == {"precision": 1 / 3, "recall": 1.0, "f1": 0.5, "support": 1}, result
    assert result["per_label"]["inconclusive"] == {"precision": None, "recall": 0.0, "f1": 0.0, "support": 1}, result

    ok = {"predicted": "supported", "category": "verifiable", "research_complete": True, "provider_status": {"web": "ok"}}
    pair = [{"claim": "A", "expected": "supported"}, {"claim": "B", "expected": "supported"}]
    assert record(pair, [ok, ok])["status"] == "complete"
    assert record(pair, [ok, None])["status"] == record(pair, [None, None])["status"] == "partial"
    assert record(pair, [ok, {**ok, "research_complete": False}])["status"] == "partial"

    failed = {**ok, "research_complete": False, "provider_status": {"web": "timeout"}}
    assert not finished({**ok, "provider_status": {"web": "error: HTTP 500"}}) and not finished({**ok, "provider_status": {}})  # no provider ran
    good_one = {**ok, "run_id": "r1"}
    partial = record(pair, [good_one, failed])
    assert [p and p["run_id"] for p in kept_predictions(partial, pair)] == ["r1", None]  # the failed one is retried
    for bad, why in (
        ({**partial, "status": "complete"}, "status"), ({**partial, "dataset_sha256": "x"}, "different dataset"),
        ({**partial, "rows": [partial["rows"][0]] * 2}, "duplicate"),
        ({**partial, "rows": [{**partial["rows"][0], "expected": "contradicted"}]}, "do not match"),
    ):
        try:
            kept_predictions(bad, pair)
        except ValueError as exc:
            assert why in str(exc), exc
        else:
            raise AssertionError(why)

    original = [{"claim": c, "expected": "supported", "source_url": u, "human_checked": "no"} for c, u in (("A", "u"), ("B", ""))]
    good = [{**r, "source_url": "u", "human_checked": "yes"} for r in original]
    assert validate(good, original) == []
    assert validate([good[0], {**good[1], "human_checked": "no"}], original) == ["line 3: not human-checked"]
    assert validate([good[0], {**good[1], "expected": "mixed"}], original) == ["line 3: label 'mixed' is not allowed"]
    assert validate([{**good[0], "source_url": ""}, good[1]], original) == ["line 2: source_url is empty"]
    assert validate([good[0], good[0]], original) == ["duplicate claim: A", "missing or reworded claim: B"]
    assert validate(good[:1], original) == ["1 rows, expected 2", "missing or reworded claim: B"]
    ai = [{**r, "human_checked": "no", "ai_checked": "yes"} for r in good]
    assert validate(ai, original, True) == [] and validate(ai, original)[0].startswith("columns are")
    assert validate(good, original, True)[0].startswith("columns are")
    assert len(validate([{**r, "human_checked": "yes"} for r in ai], original, True)) == 2  # an AI check never claims a human one
    assert record(ai, [None, None])["label_review"].startswith("ai_checked") and record(good, [None, None])["label_review"] == "human_checked"
    assert validate([{"claim": "A"}], original)[0].startswith("columns are")
    print("self-test passed")


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--api", default="http://127.0.0.1:8010/api")
    parser.add_argument("--csv", type=Path, help="default: claim_eval.csv, or claim_eval.ai_checked.csv with --provisional")
    parser.add_argument("--out", type=Path, help="new JSON file for the summary and per-row predictions (required for a real run)")
    parser.add_argument("--resume", type=Path, help="partial results file whose finished claims are kept; it is not changed")
    parser.add_argument("--provisional", action="store_true", help="use AI-checked labels; results are not human-validated")
    parser.add_argument("--validate", action="store_true", help="check the reviewed labels and stop")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        return self_test()

    if hashlib.sha256(ORIGINAL.read_text(encoding="utf-8").encode()).hexdigest() != ORIGINAL_SHA256:
        raise SystemExit(f"Not evaluated: {ORIGINAL.name} has changed.")
    rows = read_rows(args.csv or (AI_CHECKED if args.provisional else CSV))
    if problems := validate(rows, read_rows(ORIGINAL), args.provisional):
        raise SystemExit("Not evaluated. Fix these with research/claim_review.html first:\n  " + "\n  ".join(problems))
    print(f"{len(rows)} {'AI-checked (PROVISIONAL, not human-verified)' if args.provisional else 'reviewed'} labels passed validation")
    if args.validate:
        return
    if not args.out:
        raise SystemExit("Not evaluated: name a results file with --out.")
    if args.provisional != ("provisional" in args.out.name):
        raise SystemExit("Not evaluated: 'provisional' must be in the --out name with --provisional, and only then.")
    if args.out.exists():
        raise SystemExit(f"Not evaluated: {args.out} already exists. Choose a new name.")
    predictions, resumed_from, config = [None] * len(rows), None, None
    if args.resume:
        try:
            prior = json.loads(args.resume.read_text(encoding="utf-8"))
            predictions = kept_predictions(prior, rows)
        except (OSError, ValueError, LookupError, TypeError, AttributeError) as exc:
            raise SystemExit(f"Not resumed: {args.resume} cannot be used: {exc!r}")
        kept, config = sum(p is not None for p in predictions), prior["config"]
        resumed_from = {"file": args.resume.name, "evaluated_at": prior["evaluated_at"], "kept": kept}
        print(f"Kept {kept} finished claims, {len(rows) - kept} to research")
    call = http_client(args.api)
    if missing := missing_providers(call("GET", "/health")):
        raise SystemExit(f"Not evaluated: {', '.join(missing)} not enabled. Set the keys in backend/.env and restart the backend.")
    save(args.out, record(rows, predictions, resumed_from))  # an unwritable path must fail before any search is paid for
    errors = 0
    for i, row in enumerate(rows):
        if predictions[i]:
            continue
        p = predict(row["claim"], call)
        if "providers" in p.get("config", {}):
            config = config or p["config"]
            if p["config"] != config:
                print("Stopped early: the backend's rules, models or settings changed. Start a new run without --resume.")
                break
        predictions[i] = p
        save(args.out, record(rows, predictions, resumed_from))
        print(f"{i + 1}/{len(rows)} expected {row['expected']:<15} got {p['predicted']:<15}{'' if finished(p) else ' INCOMPLETE'} {row['claim'][:60]}", flush=True)
        errors = errors + 1 if p["predicted"] == "error" else 0
        if errors == 2:
            print("Stopped early: 2 API errors in a row.")
            break
    result = record(rows, predictions, resumed_from)
    print(json.dumps(result["summary"], indent=2))
    if result["status"] != "complete":
        raise SystemExit(f"PARTIAL RUN, not a valid result: {result['summary']['scored']} of {len(rows)} claims have complete research. Saved to {args.out}. Continue with --resume {args.out} and a new --out.")
    print(f"Complete. Labels: {result['label_review']}. Saved to {args.out}")


if __name__ == "__main__":
    main()
