"""Evaluate the app's own image, voice and video checks on labelled files. Models and cut-offs are used as they are, never changed.

    python media_eval.py check  <manifest.csv>
    python media_eval.py score  <manifest.csv> --split test --out <new records.csv> [--limit N]
    python media_eval.py report <records.csv> [--ai-share 0.05] [--out <new report.json>]
    python media_eval.py --self-test

The manifest has one row per file, with these columns:
  id, path (relative to the manifest), media_type (image, audio, video), split (train, validation, test),
  label (genuine, synthetic, manipulated), label_basis (how the label is known), source, source_url, licence,
  method (generator or manipulation; empty for genuine files), group (speaker, original photo or original video),
  condition (clean, noisy, compressed, replayed, ...), language
`score` refuses a manifest that fails `check`. `train` files are never scored. Cut-offs may only be chosen on `validation`.
"""

import argparse
import csv
import hashlib
import json
import sys
import tempfile
import time
from collections import Counter, defaultdict
from pathlib import Path

import cv2
import numpy as np
from sklearn.metrics import roc_auc_score

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

COLUMNS = ("id", "path", "media_type", "split", "label", "label_basis", "source", "source_url", "licence", "method", "group", "condition", "language")
REQUIRED = ("id", "path", "label_basis", "source", "licence", "group")
ALLOWED = {"media_type": ("image", "audio", "video"), "split": ("train", "validation", "test"), "label": ("genuine", "synthetic", "manipulated")}
FLAGGED, CLEARED = ("likely_ai", "likely_synthetic"), ("likely_not_ai",)
NEAR_BITS = 6  # of 64; picture hashes this close count as the same picture
GROUPS = ("source", "method", "condition", "language", "size")


# --- manifest ---------------------------------------------------------------------------------------------------------


def picture_hash(gray: np.ndarray) -> int:
    """64 bits that survive resizing and recompression, but not cropping, mirroring or rotation. Unstable on pictures with almost no detail."""
    small = cv2.resize(gray, (32, 32), interpolation=cv2.INTER_AREA).astype(np.float32)
    low = cv2.dct(small)[:8, :8].ravel()
    return int("".join("1" if v > np.median(low[1:]) else "0" for v in low), 2)


def fingerprints(path: Path, media_type: str) -> tuple[str, list[int]]:
    """SHA-256 of the file, and picture hashes. Videos give three; sound gives none, so `group` must keep speakers apart."""
    from PIL import Image, ImageOps

    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if media_type == "image":
        with Image.open(path) as image:
            return digest, [picture_hash(np.asarray(ImageOps.exif_transpose(image).convert("L")))]
    if media_type == "video":
        from app.models.video import frames

        shots = [cv2.cvtColor(f, cv2.COLOR_BGR2GRAY) for _, _, f in frames._sample(path)]
        return digest, [picture_hash(shots[i]) for i in sorted({len(shots) // 4, len(shots) // 2, 3 * len(shots) // 4})] if shots else []
    return digest, []


def load(manifest: Path) -> list[dict]:
    with open(manifest, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if missing := set(COLUMNS) - set(reader.fieldnames or []):
            raise SystemExit(f"The manifest has no column {', '.join(sorted(missing))}")
        return [{k: (r[k] or "").strip() for k in COLUMNS} | {"file": manifest.parent / (r["path"] or "").strip()} for r in reader]


def check(rows: list[dict]) -> list[str]:
    """Everything that makes the set unfit for a fair evaluation."""
    errors, marks = [], []
    for name, n in Counter(r["id"] for r in rows).items():
        if n > 1:
            errors.append(f"{name}: used for {n} rows")
    for r in rows:
        errors += [f"{r['id']}: no {c}" for c in REQUIRED if not r[c]]
        errors += [f"{r['id']}: {c} is '{r[c]}'" for c, ok in ALLOWED.items() if r[c] not in ok]
        if (r["label"] == "genuine") == bool(r["method"]):
            errors.append(f"{r['id']}: method must be given for synthetic and manipulated files, and only for them")
        if not r["file"].is_file():
            errors.append(f"{r['id']}: file not found")
            continue
        try:
            marks.append((r, *fingerprints(r["file"], r["media_type"])))
        except Exception as exc:
            errors.append(f"{r['id']}: cannot be read ({type(exc).__name__})")
    splits = defaultdict(set)
    for r in rows:
        splits[r["media_type"], r["group"]].add(r["split"])
    errors += [f"group {g} is in several splits: {', '.join(sorted(s))}" for (_, g), s in splits.items() if g and len(s) > 1]
    errors += _copies(marks)
    return errors


def _copies(marks) -> list[str]:
    out, by_digest = [], defaultdict(list)
    for r, digest, _ in marks:
        by_digest[digest].append(r)
    for same in by_digest.values():
        out += [f"{a['id']} and {same[0]['id']} are the same file" for a in same[1:]]
    pictures = [(r, h) for r, _, hashes in marks for h in hashes]
    values = np.array([h for _, h in pictures], np.uint64)
    seen = set()
    for i, (a, _) in enumerate(pictures):
        for j in np.flatnonzero(np.bitwise_count(values[i + 1 :] ^ values[i]) <= NEAR_BITS) + i + 1:
            b = pictures[j][0]
            pair = tuple(sorted((a["id"], b["id"])))
            if a["split"] != b["split"] and a["id"] != b["id"] and pair not in seen:
                seen.add(pair)
                out.append(f"{a['id']} ({a['split']}) and {b['id']} ({b['split']}) look like the same picture")
    return out


# --- scoring ----------------------------------------------------------------------------------------------------------


def run_check(path: Path, media_type: str, folder: Path) -> dict:
    """The app's own code, so that the result describes what a user sees."""
    if media_type == "image":
        from PIL import Image, ImageOps

        from app.models.image import detector

        with Image.open(path) as image:
            size, rgb = image.size, ImageOps.exif_transpose(image.convert("RGB"))
        found = detector.predict(rgb)
        return {"verdict": found["verdict"], "score": found["probability"], "raw_score": found.get("raw_logit"), "low": detector.CARD["low"], "flag_from": detector.CARD["high"],
                "detector": f"{detector.REPO}@{detector.REVISION[:8]}", "size": f"{size[0]}x{size[1]}", "preprocessing": "turned upright, short side to 440, centre 384x384"}
    if media_type == "audio":
        from app.models.audio import speech

        found = speech.analyze(path)
        return {"verdict": found["detector"]["verdict"], "score": found["detector"]["score"], "raw_score": found["detector"]["score"], "low": None, "flag_from": speech.FLAG,
                "detector": f"{speech.REPO}@{speech.REVISION[:8]}", "size": f"{found['features']['duration_seconds']} s, {found['features']['sample_rate']} Hz",
                "preprocessing": f"mono {speech.RATE} Hz, up to {speech.MAX_WINDOWS} sections of 8 s, median"}
    from app.models.image import detector
    from app.models.video import frames

    found = frames.analyze(path, folder / "frames")
    return {"verdict": found["summary"]["verdict"], "score": found["summary"]["median_probability"], "raw_score": found["summary"]["median_probability"], "low": detector.CARD["low"],
            "flag_from": detector.CARD["high"], "detector": found["card"]["detector"], "size": f"{found['duration_seconds']} s, {'x'.join(map(str, found['frame_size']))}",
            "preprocessing": f"{frames.FRAMES} frames, median"}


def outcome(label: str, verdict: str | None) -> str:
    if verdict in (None, "not_scored"):
        return "not scored"
    truth = label != "genuine"
    if verdict in FLAGGED:
        return "correct" if truth else "false alarm"
    if verdict in CLEARED:
        return "missed" if truth else "correct"
    return "inconclusive"


def score(rows: list[dict]) -> list[dict]:
    out = []
    with tempfile.TemporaryDirectory() as folder:
        for r in rows:
            started = time.perf_counter()
            try:
                found = {"error": "", **run_check(r["file"], r["media_type"], Path(folder))}
            except Exception as exc:
                found = {"error": type(exc).__name__, "verdict": None, "score": None}
            out.append({c: r[c] for c in COLUMNS} | {"sha256": hashlib.sha256(r["file"].read_bytes()).hexdigest()} | found
                       | {"outcome": outcome(r["label"], found["verdict"]), "seconds": round(time.perf_counter() - started, 2)})
    return out


# --- numbers ----------------------------------------------------------------------------------------------------------


def wilson(hits: int, n: int) -> list[float] | None:
    if not n:
        return None
    p, z = hits / n, 1.96
    middle, half = p + z * z / (2 * n), z * (p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5
    return [round(max(0, middle - half) / (1 + z * z / n), 4), round((middle + half) / (1 + z * z / n), 4)]


def calibration_error(p: np.ndarray, y: np.ndarray, bins=10) -> float:
    """Both classes count the same, as in the app's calibration."""
    weight = np.where(y, 0.5 / y.sum(), 0.5 / (~y).sum())
    index = np.minimum((p * bins).astype(int), bins - 1)
    return float(sum(abs((weight * (p - y))[index == b].sum()) for b in range(bins)))


def metrics(records: list[dict], ai_share: float) -> dict:
    """Positive means synthetic or manipulated. An inconclusive answer is not a flag, so for a synthetic file it lowers recall."""
    scored = [r for r in records if r["outcome"] != "not scored"]
    table = {t: Counter() for t in ("synthetic or manipulated", "genuine")}
    for r in scored:
        answer = "flagged" if r["verdict"] in FLAGGED else "cleared" if r["verdict"] in CLEARED else "inconclusive"
        table["genuine" if r["label"] == "genuine" else "synthetic or manipulated"][answer] += 1
    ai, real = table.values()
    n_ai, n_real, tp, fp = sum(ai.values()), sum(real.values()), ai["flagged"], real["flagged"]
    recall, fpr = tp / n_ai if n_ai else None, fp / n_real if n_real else None
    precision = tp / (tp + fp) if tp + fp else None

    def precision_at(share: float, alarms: float | None) -> float | None:
        if recall is None or alarms is None or not (hits := share * recall) + (wrong := (1 - share) * alarms):
            return None
        return hits / (hits + wrong)

    # No false alarm in a small set does not mean that there are none, so the upper limit gives the cautious figure.
    most_alarms = wilson(fp, n_real)[1] if n_real else None
    out = {
        "files": len(records), "scored": len(scored), "not_scored_or_failed": len(records) - len(scored),
        "confusion": {k: {a: v[a] for a in ("flagged", "inconclusive", "cleared")} for k, v in table.items()},
        "recall": recall, "recall_95": wilson(tp, n_ai), "false_negative_rate": None if recall is None else 1 - recall,
        "false_positive_rate": fpr, "false_positive_rate_95": wilson(fp, n_real),
        "precision_in_this_set": precision, "f1_in_this_set": 2 * tp / (2 * tp + fp + n_ai - tp) if n_ai else None,
        "precision_if_half_are_ai": precision_at(0.5, fpr), f"precision_if_{ai_share:.0%}_are_ai": precision_at(ai_share, fpr),
        f"cautious_precision_if_{ai_share:.0%}_are_ai": precision_at(ai_share, most_alarms),
    }
    if n_ai and n_real:
        y = np.array([r["label"] != "genuine" for r in scored])
        p = np.array([float(r["score"]) for r in scored])
        out["roc_auc"] = float(roc_auc_score(y, p))
        if scored[0]["media_type"] == "image":  # the only score that was calibrated
            out["calibration_error"] = calibration_error(p, y)
    return {k: round(v, 4) if isinstance(v, float) else v for k, v in out.items()}


def _size(r: dict) -> str:
    if r["media_type"] != "image" or not r.get("size"):
        return ""
    short = min(map(int, r["size"].split("x")))
    return "short side under 512" if short < 512 else "short side 512 to 1023" if short < 1024 else "short side 1024 or more"


def report(records: list[dict], ai_share: float) -> dict:
    out = {}
    for split in sorted({r["split"] for r in records}):
        for media in sorted({r["media_type"] for r in records}):
            part = [r | {"size": _size(r)} for r in records if (r["split"], r["media_type"]) == (split, media)]
            if part:
                out[f"{split} {media}"] = {
                    "detectors": sorted({r["detector"] for r in part if r.get("detector")}), "flag_from": sorted({str(r["flag_from"]) for r in part if r.get("flag_from")}),
                    "all": metrics(part, ai_share),
                    **{f"by {g}": {v: metrics([r for r in part if r[g] == v], ai_share) for v in sorted({r[g] for r in part if r[g]})} for g in GROUPS},
                }
    return out


def read_records(path: Path) -> list[dict]:
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def write_records(path: Path, records: list[dict]):
    names = list(dict.fromkeys(k for r in records for k in r))
    with open(path, "x", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, names)
        writer.writeheader()
        writer.writerows(records)


# --- self-test --------------------------------------------------------------------------------------------------------


def self_test():
    from PIL import Image

    def record(label, verdict, s):
        return {"label": label, "verdict": verdict, "score": s, "media_type": "image", "split": "test", "source": "a", "outcome": outcome(label, verdict)}

    records = [record("synthetic", "likely_ai", 0.9)] * 6 + [record("synthetic", "inconclusive", 0.5)] * 2 + [record("synthetic", "likely_not_ai", 0.1)] * 2
    records += [record("genuine", "likely_ai", 0.9)] * 1 + [record("genuine", "likely_not_ai", 0.1)] * 19 + [record("genuine", "not_scored", None)]
    m = metrics(records, 0.05)
    assert (m["recall"], m["false_positive_rate"], m["false_negative_rate"]) == (0.6, 0.05, 0.4) and m["not_scored_or_failed"] == 1
    assert m["precision_in_this_set"] == round(6 / 7, 4) and m["f1_in_this_set"] == round(12 / 17, 4)
    assert m["precision_if_half_are_ai"] == round(0.6 / 0.65, 4) and m["precision_if_5%_are_ai"] == round(0.03 / (0.03 + 0.0475), 4)
    assert m["cautious_precision_if_5%_are_ai"] < m["precision_if_5%_are_ai"]
    assert m["confusion"]["genuine"] == {"flagged": 1, "inconclusive": 0, "cleared": 19}
    assert calibration_error(np.array([0.0, 1.0]), np.array([False, True])) == 0
    only_real = metrics([record("genuine", "likely_not_ai", 0.1)], 0.05)
    assert only_real["recall"] is None and "roc_auc" not in only_real

    with tempfile.TemporaryDirectory() as name:
        folder = Path(name)
        for i in range(3):
            blobs = np.random.default_rng(i).integers(0, 255, (12, 18), np.uint8)
            Image.fromarray(blobs).resize((600, 400), Image.Resampling.BICUBIC).save(folder / f"{i}.png")
        Image.open(folder / "0.png").resize((300, 200)).save(folder / "copy.jpg", quality=60)
        base = dict.fromkeys(COLUMNS, "") | {"media_type": "image", "split": "test", "label": "genuine", "label_basis": "self-test", "source": "s", "licence": "none"}
        rows = [base | {"id": str(i), "path": f"{i}.png", "group": f"g{i}", "file": folder / f"{i}.png"} for i in range(3)]
        assert check(rows) == []
        copy = base | {"id": "c", "path": "copy.jpg", "group": "g9", "split": "validation", "file": folder / "copy.jpg"}
        assert check([*rows, copy]) == ["0 (test) and c (validation) look like the same picture"]
        assert check([*rows, copy | {"split": "test"}]) == []
        assert any("several splits" in e for e in check([rows[0], rows[1] | {"group": "g0", "split": "validation"}]))
        bad = check([rows[0] | {"licence": ""}, rows[1] | {"label": "fake"}, rows[2] | {"method": "x"}])
        assert len(bad) == 4 and any("no licence" in e for e in bad)
        assert any("same file" in e for e in check([rows[0], rows[0] | {"id": "again"}]))
    print("self-test passed")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--self-test", action="store_true")
    commands = parser.add_subparsers(dest="command")
    c = commands.add_parser("check")
    c.add_argument("manifest", type=Path)
    s = commands.add_parser("score")
    s.add_argument("manifest", type=Path)
    s.add_argument("--split", choices=("validation", "test"), required=True)
    s.add_argument("--out", type=Path, required=True)
    s.add_argument("--limit", type=int)
    r = commands.add_parser("report")
    r.add_argument("records", type=Path)
    r.add_argument("--ai-share", type=float, default=0.05, help="assumed share of AI files in real use, for a realistic precision")
    r.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.self_test:
        return self_test()
    if not args.command:
        parser.error("choose check, score or report")
    if getattr(args, "out", None) and args.out.exists():
        parser.error(f"{args.out} exists; earlier results are never overwritten")
    if args.command == "report":
        if not 0 < args.ai_share < 1:
            parser.error("--ai-share must be between 0 and 1")
        text = json.dumps(report(read_records(args.records), args.ai_share), indent=1)
        if args.out:
            args.out.write_text(text, encoding="utf-8")
        return print(text)
    rows = load(args.manifest)
    if errors := check(rows):
        raise SystemExit("\n".join(errors) + f"\n{len(errors)} problems. Nothing was scored.")
    print(f"{len(rows)} files, no problems:", dict(Counter(f"{r['split']} {r['media_type']} {r['label']}" for r in rows)))
    if args.command == "score":
        write_records(args.out, score([r for r in rows if r["split"] == args.split][: args.limit]))


if __name__ == "__main__":
    main()
