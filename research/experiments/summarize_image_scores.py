"""Compare detectors, then calibrate the chosen one on validation and measure it on the test splits.

Usage: python summarize_image_scores.py <chosen model>
Writes research/results/image_detector_eval.json and the backend's calibration.json.
"""

import csv
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "research/results"
MODELS = ("community_forensics", "frontier", "ateeqq", "haywoodsloan")
SIGNALS = ("noise_outliers", "compression_outliers", "spectral_peak")
NAMES = {"core-test": "Benchmark images", "reddit-test": "Images found on Reddit"}
LIKELY = 0.8  # calibrated probability a verdict needs before it says "likely"
MAX_ERROR = 0.05  # share of either class allowed on the wrong side of the verdict bands, on validation


def load(split):
    with open(RESULTS / f"image_scores_{split}.csv", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def column(rows, name):
    return np.array([float(r[name] or 0) for r in rows])


def auc(y, s):
    order, ranks = np.argsort(s, kind="stable"), np.empty(len(s))
    values, inverse, counts = np.unique(s, return_inverse=True, return_counts=True)
    ranks = (np.cumsum(counts) - (counts - 1) / 2)[inverse]
    n1, n0 = y.sum(), (1 - y).sum()
    return float((ranks[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))


def sigmoid(x):
    return 1 / (1 + np.exp(-np.clip(x, -60, 60)))


def fit_platt(s, y):
    """Newton's method, classes weighted equally so the probability assumes a 50/50 prior."""
    x = np.stack([s, np.ones_like(s)], 1)
    w = np.where(y == 1, 0.5 / y.mean(), 0.5 / (1 - y.mean()))
    beta = np.zeros(2)
    for _ in range(100):
        p = sigmoid(x @ beta)
        hessian = (x * (w * p * (1 - p))[:, None]).T @ x + 1e-6 * np.eye(2)
        step = np.linalg.solve(hessian, x.T @ (w * (y - p)) - 1e-6 * beta)
        beta += step
        if np.abs(step).max() < 1e-9:
            break
    return beta


def calibration_error(p, y, bins=10):
    index = np.minimum((p * bins).astype(int), bins - 1)
    return float(sum(abs(p[index == b].mean() - y[index == b].mean()) * (index == b).mean() for b in range(bins) if (index == b).any()))


def balanced(y, pred):
    return float((pred[y == 1].mean() + (~pred[y == 0]).mean()) / 2)


def band_metrics(p, y, low, high):
    flagged, cleared = p >= high, p <= low
    tp, fp, fn = (flagged & (y == 1)).sum(), (flagged & (y == 0)).sum(), (~flagged & (y == 1)).sum()
    return {
        "images": len(y),
        "auc": auc(y, p),
        "flagged_ai_correct": float(flagged[y == 1].mean()),
        "real_flagged_ai": float(flagged[y == 0].mean()),
        "ai_cleared": float(cleared[y == 1].mean()),
        "inconclusive": float((~flagged & ~cleared).mean()),
        "precision": float(tp / max(tp + fp, 1)),
        "f1": float(2 * tp / max(2 * tp + fp + fn, 1)),
        "calibration_error": calibration_error(p, y),
    }


def main(chosen):
    val, tests = load("core-validation"), {s: load(s) for s in NAMES}
    y_val = column(val, "label").astype(int)
    report = {"comparison": {}, "forensic_signal_auc": {}}
    for m in MODELS:
        # Both views share one calibration because the app cannot know how a file was shared.
        fit = fit_platt(np.r_[column(val, f"{m}:original"), column(val, f"{m}:web")], np.r_[y_val, y_val])
        for split, rows in tests.items():
            y = column(rows, "label").astype(int)
            for view in ("original", "web"):
                p = sigmoid(column(rows, f"{m}:{view}") * fit[0] + fit[1])
                report["comparison"][f"{m} | {split} | {view}"] = {"auc": auc(y, p), "balanced_accuracy": balanced(y, p >= 0.5), "real_wrong": float((p >= 0.5)[y == 0].mean())}
    for split, rows in tests.items():
        y = column(rows, "label").astype(int)
        report["forensic_signal_auc"][split] = {s: auc(y, column(rows, s)) for s in SIGNALS}

    s = np.r_[column(val, f"{chosen}:original"), column(val, f"{chosen}:web")]
    y2 = np.r_[y_val, y_val]
    slope, intercept = fit_platt(s, y2)
    p = sigmoid(s * slope + intercept)
    high = max(LIKELY, float(np.quantile(p[y2 == 0], 1 - MAX_ERROR)))
    low = min(1 - LIKELY, float(np.quantile(p[y2 == 1], MAX_ERROR)))
    splits = {}
    for split, rows in tests.items():
        y = column(rows, "label").astype(int)
        for view, suffix in (("original", ""), ("web", ", recompressed")):
            q = sigmoid(column(rows, f"{chosen}:{view}") * slope + intercept)
            splits[f"{split}:{view}"] = {"name": NAMES[split] + suffix, **band_metrics(q, y, low, high)}
    report["chosen"] = {"model": chosen, "slope": slope, "intercept": intercept, "low": low, "high": high, "splits": splits}
    rounded = json.loads(json.dumps(report), parse_float=lambda v: round(float(v), 4))
    (RESULTS / "image_detector_eval.json").write_text(json.dumps(rounded, indent=2), encoding="utf-8")
    (ROOT / "backend/app/models/image/calibration.json").write_text(json.dumps(rounded["chosen"], indent=2), encoding="utf-8")

    for k, v in rounded["comparison"].items():
        print(f"{k:50} {v}")
    print(json.dumps({"signals": rounded["forensic_signal_auc"], "chosen": rounded["chosen"]}, indent=1))


if __name__ == "__main__":
    assert auc(np.array([0, 0, 1, 1]), np.array([1, 2, 2, 3])) == 0.875
    main(sys.argv[1])
