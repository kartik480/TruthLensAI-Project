"""Run research/claim_eval.csv through the TruthLens claim API and score the outcomes.

Each CSV row is one sentence, so the first extracted claim's outcome is the prediction.
Rows whose research is incomplete (a provider failed or timed out) are counted apart, not scored.

Costs: every verifiable row runs real research. With Tavily configured that is 2 searches per row
(about 80 for this file). The labels are unchecked drafts (human_checked = no); check them before
trusting the numbers.

    python research/experiments/eval_claims.py --api http://127.0.0.1:8010/api --out research/results/claim_eval.json
    python research/experiments/eval_claims.py --self-test     # fake responses, no server needed
"""

import argparse
import csv
import json
import time
import urllib.request
from collections import Counter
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


def predict(text: str, call, poll_s: float = 5, timeout_s: float = 1800, sleep=time.sleep) -> tuple[str, bool]:
    """Return (outcome, research_complete) for the first claim extracted from text."""
    run = call("POST", "/claims", {"text": text})
    if not run["claims"]:
        return "not_verifiable", True
    if any(c["category"] == "verifiable" for c in run["claims"]):
        call("POST", f"/claim-runs/{run['id']}/research", {})
        deadline = time.monotonic() + timeout_s
        while call("GET", f"/claim-runs/{run['id']}")["status"] == "researching":
            if time.monotonic() > deadline:
                return "timeout", False
            sleep(poll_s)
    report = call("GET", f"/claim-runs/{run['id']}/assessment")
    assessment = report["claims"][0]["assessment"]
    return assessment["outcome"], assessment["research_complete"]


def score(rows: list[dict], predictions: list[tuple[str, bool]]) -> dict:
    scored = [(r["expected"], p) for r, (p, complete) in zip(rows, predictions) if complete]
    not_supported = [p for e, p in scored if e != "supported"]
    not_contradicted = [p for e, p in scored if e != "contradicted"]
    return {
        "rows": len(rows),
        "scored": len(scored),
        "incomplete": len(rows) - len(scored),
        "accuracy": sum(e == p for e, p in scored) / len(scored) if scored else None,
        # Share of claims that should NOT be supported which the system called supported (and likewise below).
        "false_supported_rate": not_supported.count("supported") / len(not_supported) if not_supported else None,
        "false_contradicted_rate": not_contradicted.count("contradicted") / len(not_contradicted) if not_contradicted else None,
        "confusion": {e: dict(Counter(p for e2, p in scored if e2 == e)) for e in OUTCOMES if any(e2 == e for e2, _ in scored)},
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
            return {"claims": [{"assessment": {"outcome": run["outcome"], "research_complete": run["complete"]}}]}
        run["polled"] += 1  # researching once, then done
        polls.append(run_id)
        return {"status": "researching" if run["polled"] == 1 else "completed"}

    rows = [
        {"claim": "A", "expected": "supported"},      # correct
        {"claim": "B", "expected": "contradicted"},   # false supported
        {"claim": "C", "expected": "contradicted"},   # correct
        {"claim": "D", "expected": "inconclusive"},   # false supported
        {"claim": "E", "expected": "supported"},      # incomplete: not scored
        {"claim": "F", "expected": "not_verifiable"}, # correct, never researched
    ]
    result = score(rows, [predict(r["claim"], call, sleep=lambda s: None) for r in rows])
    assert (result["rows"], result["scored"], result["incomplete"]) == (6, 5, 1), result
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
    call, predictions = http_client(args.api), []
    for i, row in enumerate(rows, 1):
        predictions.append(predict(row["claim"], call))
        print(f"{i}/{len(rows)} expected {row['expected']:<15} got {predictions[-1][0]:<15} {row['claim'][:60]}", flush=True)
    result = score(rows, predictions)
    print(json.dumps(result, indent=2))
    if args.out:
        rows_out = [{**r, "predicted": p, "research_complete": c} for r, (p, c) in zip(rows, predictions)]
        args.out.write_text(json.dumps({"summary": result, "rows": rows_out}, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
