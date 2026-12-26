"""Run research/claim_eval.csv through the TruthLens claim API and score the outcomes.

Each CSV row is one sentence, so the first extracted claim's outcome is the prediction.
Rows whose research is incomplete (a provider failed or timed out) are counted apart, not scored.
It refuses to run until every label is human_checked = yes and all three providers are enabled with keys.
Scoring is deterministic, but live search results change over time: the saved file keeps the date, versions and every
prediction so a score can be recomputed and explained.

Costs: every verifiable row runs real research. With Tavily configured that is 2 searches per row
(about 84 for this file). Check the labels with research/claim_review.html first.

    python research/experiments/eval_claims.py --api http://127.0.0.1:8010/api --out research/results/claim_eval.json
    python research/experiments/eval_claims.py --self-test     # fake responses, no server needed
"""

import argparse
import csv
import json
import time
import urllib.request
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

OUTCOMES = ["supported", "contradicted", "mixed", "inconclusive", "not_verifiable"]
CSV = Path(__file__).resolve().parents[1] / "claim_eval.csv"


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
    except (OSError, ValueError) as exc:  # one failed row must not lose the rows already paid for
        return {"predicted": "error", "category": "unknown", "research_complete": False, "provider_status": {"api": f"error: {exc}"}}
    return {"predicted": assessment["outcome"], "category": category, "research_complete": assessment["research_complete"], "provider_status": assessment["provider_status"], "run_id": run["id"], "config": run.get("config", {})}


def score(rows: list[dict], predictions: list[dict]) -> dict:
    scored = [(r["expected"], p["predicted"], p["category"]) for r, p in zip(rows, predictions) if p["research_complete"]]
    not_supported = [p for e, p, _ in scored if e != "supported"]
    not_contradicted = [p for e, p, _ in scored if e != "contradicted"]

    def accuracy(group):
        return {"scored": len(group), "accuracy": sum(e == p for e, p, _ in group) / len(group) if group else None}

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
        "confusion": {e: dict(Counter(p for e2, p, _ in scored if e2 == e)) for e in OUTCOMES if any(e2 == e for e2, _, _ in scored)},
        "by_expected": {k: accuracy([x for x in scored if x[0] == k]) for k in OUTCOMES if any(x[0] == k for x in scored)},
        "by_category": {k: accuracy([x for x in scored if x[2] == k]) for k in sorted({x[2] for x in scored})},
    }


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
    print("self-test passed")


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--api", default="http://127.0.0.1:8010/api")
    parser.add_argument("--csv", type=Path, default=CSV)
    parser.add_argument("--out", type=Path, help="write the summary and per-row predictions as JSON")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        return self_test()

    rows = list(csv.DictReader(args.csv.open(encoding="utf-8")))
    bad = [r["expected"] for r in rows if r["expected"] not in OUTCOMES]
    assert not bad, f"unknown expected labels: {bad}"
    if unchecked := sum(r["human_checked"] != "yes" for r in rows):
        raise SystemExit(f"Not evaluated: {unchecked} of {len(rows)} labels are not human-checked. Use research/claim_review.html first.")
    call, predictions = http_client(args.api), []
    if missing := missing_providers(call("GET", "/health")):
        raise SystemExit(f"Not evaluated: {', '.join(missing)} not enabled. Set the keys in backend/.env and restart the backend.")
    for i, row in enumerate(rows, 1):
        predictions.append(predict(row["claim"], call))
        print(f"{i}/{len(rows)} expected {row['expected']:<15} got {predictions[-1]['predicted']:<15}{'' if predictions[-1]['research_complete'] else ' INCOMPLETE'} {row['claim'][:60]}", flush=True)
    result = score(rows, predictions)
    print(json.dumps(result, indent=2))
    if args.out:
        rows_out = [{**r, **p} for r, p in zip(rows, predictions)]
        # Rules, models, thresholds and source lists are the same for every row; keep them once.
        configs = [r.pop("config", {}) for r in rows_out]
        config = next((c for c in configs if "providers" in c), {})
        record = {"evaluated_at": datetime.now(timezone.utc).isoformat(), "config": config, "summary": result, "rows": rows_out}
        args.out.write_text(json.dumps(record, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
