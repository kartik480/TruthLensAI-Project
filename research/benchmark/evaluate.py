"""Score saved answers of the app against labels that people made for new data. It runs no model and no search.

    python research/benchmark/evaluate.py check    <dataset folder> [--out <new audit.json>]
    python research/benchmark/evaluate.py freeze   <dataset folder>
    python research/benchmark/evaluate.py score    <dataset folder> --split validation --predictions <answers.csv> --out <new result.json>
    python research/benchmark/evaluate.py score    <dataset folder> --split test --predictions <answers.csv> --out <new result.json> \\
                                                   --registration research/benchmark/registrations/<plan>.md --opened-by <code> --reason "<why>"
    python research/benchmark/evaluate.py register <dataset folder> --used-for "<what it changed>"
    python research/benchmark/evaluate.py hash-media   # once per computer: fingerprints of the pictures and clips used in development

A dataset folder holds dataset.json and records.csv. Kinds: claims, passages, fusion, media. Formats, rules and figures:
docs/M19_INDEPENDENT_BENCHMARK_PROTOCOL.md. Any problem found by `check` stops `score`. Nothing is dropped in silence.
"""

import argparse
import ast
import csv
import hashlib
import json
import platform
import random
import re
import sqlite3
import subprocess
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

BENCH = Path(__file__).resolve().parent
ROOT = BENCH.parents[1]
sys.path[:0] = [str(BENCH.parent / "review"), str(BENCH.parent / "experiments"), str(ROOT / "backend")]
import media_eval  # noqa: E402
import review  # noqa: E402
from eval_passages import gold  # noqa: E402

from app.cef.fusion import LABELS as ASSESSMENTS  # noqa: E402

VERSION = "benchmark-evaluate/1"
SEED, ROUNDS, FEW_GROUPS, FEW_ITEMS = 19, 2000, 10, 30
SAME_CLAIM, SAME_TEXT = 0.6, 0.5  # shares of common words, and of common five-word runs, from which a person has to look
SPLITS = ("train", "validation", "test")
OUTCOMES = ("supported", "contradicted", "mixed", "inconclusive", "not_verifiable")
READ = {"supports": "support", "direct_support": "support", "contradicts": "contradiction", "direct_contradiction": "contradiction",
        **dict.fromkeys(("context", "unrelated", "insufficient", "contextual_support", "contextual_contradiction"))}
CONCERNS = ("claim_contradicted", "media_likely_synthetic", "possible_out_of_context", "conflicting_evidence")
LEVELS = ("none", "weak", "moderate", "strong")
PEOPLE = ("label", "label_1", "label_2", "labeller_1", "labeller_2", "label_basis")
KINDS = {  # required columns; labels; allowed answers
    "claims": (("id", "claim", "split", "group", *PEOPLE), review.DECISIONS["claims"], OUTCOMES),
    "passages": (("id", "claim_id", "claim", "passage", "source_url", "split", "group", *PEOPLE), review.DECISIONS["passages"], tuple(READ)),
    "fusion": (("id", "claim", "media_types", "media_ids", "split", "group", *PEOPLE), (*ASSESSMENTS, "cannot_decide"), tuple(ASSESSMENTS)),
    "media": (media_eval.COLUMNS, media_eval.ALLOWED["label"], ("likely_ai", "likely_synthetic", "likely_not_ai", "inconclusive")),
}
MAY_BE_EMPTY = {"fusion": ("claim", "media_types", "media_ids"), "media": media_eval.COLUMNS}  # media_eval has its own rules
CARD = ("name", "version", "kind", "purpose", "source", "licence", "collected_how", "labels_made_by", "labellers_saw_app_answers", "labellers_saw_public_labels", "prepared_by")
ANSWER_CARD = ("made_at", "code_commit", "models", "config")
DEFINITIONS = {
    "share": "value = count / of. The 95% range is a Wilson interval that counts groups of related records, not records. This is cautious: it treats a group as one observation.",
    "resampled": f"F1, macro F1, ROC AUC and media precision: whole groups are drawn again with replacement; the range holds the middle 95%. None when fewer than {FEW_GROUPS} groups or when every draw gives one value.",
    "few": f"Fewer than {FEW_ITEMS} records: quote counts only.",
    "precision": "Of the records with this answer, the share that carries this label.", "recall": "Of the records with this label, the share that got this answer.",
    "macro_f1": "Mean F1 of the labels that occur.", "accuracy_if_unanswered_is_wrong": "Accuracy when records without a usable answer count as errors.",
    "false_<label>": "Of the records without this label, the share that got it as an answer.",
    "coverage": "Share that got an answer other than inconclusive (claims) or insufficient_evidence (fusion).",
    "relevance": "A passage is evidence if its label is direct_*, and in the second table also if it is indirect_*. It is counted if the app read it as for or against.",
    "concern": f"An assessment that warns: {', '.join(CONCERNS)}.",
    "media": "Positive means synthetic or manipulated. Inconclusive is not a flag. media_eval.py defines the figures.",
}


class Refused(Exception):
    pass


# --- files ------------------------------------------------------------------------------------------------------------


def table(path: Path) -> tuple[list[str], list[dict]]:
    with open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        rows = []
        for r in reader:
            if None in r:  # an unquoted comma: the cells after it would be read as the wrong columns
                raise ValueError(f"{path.name}, line {reader.line_num}: more cells than columns")
            rows.append({k: (v or "").strip() for k, v in r.items()})
        return list(reader.fieldnames or []), rows


def append(path: Path, row: dict):
    names, _ = table(path)
    with open(path, "a", encoding="utf-8", newline="") as f:
        csv.DictWriter(f, names).writerow(row)


def git(*args: str) -> tuple[bool, str]:
    done = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True, encoding="utf-8")
    return done.returncode == 0, done.stdout.strip()


def many(text: str) -> list[str]:
    return [x.strip() for x in text.split(";") if x.strip()]


# --- related records and copies ---------------------------------------------------------------------------------------


def words(text: str) -> list[str]:
    return re.findall(r"\w+", text.casefold())


def marks(kind: str, text: str) -> set:
    w = words(text)
    return set(w) if kind == "claims" else {tuple(w[i : i + 5]) for i in range(max(1, len(w) - 4))} if w else set()


def alike(kind: str, a: set, b: set) -> bool:
    if not a or not b:
        return False
    common = len(a & b)
    return common >= SAME_CLAIM * len(a | b) if kind == "claims" else common >= SAME_TEXT * min(len(a), len(b))


def pairs(kind: str, rows: list[dict]):
    field = "passage" if kind == "passages" else "claim"
    seen = [marks("passages" if kind == "passages" else "claims", r[field]) for r in rows]
    for i, a in enumerate(seen):
        for j in range(i):
            if alike("passages" if kind == "passages" else "claims", a, seen[j]):
                yield j, i


def families(kind: str, rows: list[dict], copies=()) -> list[str]:
    """One name for all records that share a group, claim or media file, directly or through others."""
    parent = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            x = parent[x]
        return x

    for n, r in enumerate(rows):
        links = [("group", g) for g in many(r["group"])]
        links += [("claim", r["claim_id"])] if kind == "passages" else [("file", m) for m in many(r["media_ids"])] if kind == "fusion" else []
        for link in links:
            parent[find(link)] = find(("row", n))
    for a, b in copies:
        parent[find(("row", a))] = find(("row", b))
    first = {}
    return [first.setdefault(find(("row", n)), r["id"]) for n, r in enumerate(rows)]


# --- used data --------------------------------------------------------------------------------------------------------


def used_texts(kind: str) -> tuple[list[tuple[str, str]], list[str]]:
    """Texts already used in development, and what could not be read. An unread file is a problem, not a pass."""
    texts, problems = [], []
    for entry in json.loads((BENCH / "used_data.json").read_text(encoding="utf-8")):
        if kind not in entry["compare"] or not entry.get("path"):
            continue
        path = ROOT / entry["path"]
        try:
            texts += [(entry["name"], t) for t in _texts(entry["read"], path, kind) if len(words(t)) >= 3]
        except (OSError, sqlite3.Error, ValueError, KeyError) as exc:
            problems.append(f"cannot compare with used data '{entry['name']}' ({type(exc).__name__}: {entry['path']})")
    return texts, problems


def _texts(how: str, path: Path, kind: str) -> list[str]:
    field = "passage" if kind == "passages" else "claim"
    if how == "dataset":
        return [r[field] for r in table(path / "records.csv")[1] if r.get(field)]
    if how == "table":
        return [r[field] for r in table(path)[1]]
    if how == "json":
        rows = json.loads(path.read_text(encoding="utf-8"))
        return [r[field] for r in (rows["cases"] if isinstance(rows, dict) else rows)]
    if how == "database":
        if not path.is_file():
            raise FileNotFoundError(path)
        db = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro&immutable=1", uri=True)
        try:
            return [t for (t,) in db.execute("SELECT excerpt FROM claim_evidence" if kind == "passages" else "SELECT text FROM claims")]
        finally:
            db.close()
    if how == "tests":
        if not (files := sorted(path.glob("test_*.py"))):
            raise FileNotFoundError(path)
        return [n.value for f in files for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))) if isinstance(n, ast.Constant) and isinstance(n.value, str) and len(n.value) < 400]
    raise ValueError(how)


def used_media() -> list[tuple[str, str, int | None]]:
    path = BENCH / "used_media.csv"
    if not path.is_file():
        raise Refused("used_media.csv is missing, so media cannot be compared with development files. Run hash-media first")
    return [(r["name"], r["sha256"], int(r["picture_hash"], 16) if r["picture_hash"] else None) for r in table(path)[1]]


def hash_media():
    """Only fingerprints are written, never pictures or sound."""
    import io

    import numpy as np
    import pyarrow.parquet as pq
    from PIL import Image

    data, out = BENCH.parent / "datasets", []

    def add(name, raw, picture):
        mark = ""
        if picture:
            with Image.open(io.BytesIO(raw)) as image:
                mark = f"{media_eval.picture_hash(np.asarray(_upright(image).convert('L'))):016x}"
        out.append({"name": name, "sha256": hashlib.sha256(raw).hexdigest(), "picture_hash": mark})

    for part in ("core-validation", "core-test", "reddit-test"):
        n = 0
        for batch in pq.ParquetFile(data / "openfake-tiny" / f"{part}.parquet").iter_batches(64, columns=["image"]):
            for image in batch.column("image").to_pylist():
                add(f"openfake-tiny/{part}/{n}", image["bytes"], True)
                n += 1
    for folder, picture in (("audio-check", False), ("preview", True)):
        for f in sorted((data / folder).rglob("*")):
            if f.is_file() and f.suffix.lower() in ((".jpg", ".jpeg", ".png", ".webp") if picture else (".wav",)):
                add(f.relative_to(data).as_posix(), f.read_bytes(), picture)
    with open(BENCH / "used_media.csv", "x", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, ("name", "sha256", "picture_hash"))
        writer.writeheader()
        writer.writerows(out)
    print(f"{len(out)} fingerprints written")


def _upright(image):
    from PIL import ImageOps

    return ImageOps.exif_transpose(image)


# --- check ------------------------------------------------------------------------------------------------------------


def load(folder: Path) -> tuple[dict, list[str], list[dict]]:
    try:
        card = json.loads((folder / "dataset.json").read_text(encoding="utf-8"))
        names, rows = table(folder / "records.csv")
    except (OSError, ValueError) as exc:
        raise Refused(f"the dataset folder needs a readable dataset.json and records.csv ({exc})") from exc
    if not isinstance(card, dict) or card.get("kind") not in KINDS:
        raise Refused(f"dataset.json needs a kind: {', '.join(KINDS)}")
    return card, names, rows


def audit(folder: Path) -> dict:
    """Every problem of a dataset. `problems` stop scoring, `notes` do not."""
    card, names, rows = load(folder)
    kind, problems, notes = card["kind"], [], []
    columns, labels, _ = KINDS[kind]
    problems += [f"dataset.json: no {k}" for k in CARD if not str(card.get(k, "")).strip()]
    if card.get("purpose") not in ("independent", "synthetic"):
        problems.append("dataset.json: purpose is 'independent' or 'synthetic' (invented, for testing this tool)")
    if not re.fullmatch(r"\d+\.\d+\.\d+", str(card.get("version", ""))):
        problems.append("dataset.json: version looks like 1.0.0")
    if card.get("labels_made_by") not in ("people", *["record"] * (kind == "media")):
        problems.append("dataset.json: labels_made_by must be 'people'" + (" or 'record' (we made the files ourselves)" if kind == "media" else ". Labels made by an AI are not verified labels"))
    problems += [f"dataset.json: {k} must be 'no'" for k in ("labellers_saw_app_answers", "labellers_saw_public_labels") if card.get(k) != "no"]
    result = {"kind": kind, "name": card.get("name"), "version": card.get("version"), "purpose": card.get("purpose"), "records": len(rows)}
    if missing := [c for c in columns if c not in names]:
        return result | {"sha256": None, "problems": [*problems, f"records.csv: no column {', '.join(missing)}"], "notes": notes, "excluded": [], "families": []}
    if not rows:
        problems.append("records.csv: there are no records")

    problems += [f"{i or '(no id)'}: used for {n} records" for i, n in Counter(r["id"] for r in rows).items() if n > 1]
    files, grouped = [], rows
    if kind == "media":
        media_rows = _manifest(folder / "records.csv")
        problems += [p for p in media_eval.check(media_rows) if ": used for" not in p] + _media_overlap(media_rows, files)
        copies = []
    else:
        for r in rows:
            problems += [f"{r['id']}: no {c}" for c in columns if not r[c] and c not in MAY_BE_EMPTY.get(kind, ())]
            problems += [f"{r['id']}: {c} is '{r[c]}'" for c in ("label", "label_1", "label_2") if r[c] and r[c] not in labels]
            if r["split"] and r["split"] not in SPLITS:
                problems.append(f"{r['id']}: split is '{r['split']}'")
            if r["labeller_1"] and r["labeller_1"] == r["labeller_2"]:
                problems.append(f"{r['id']}: both labels come from the same person")
            if r["label_1"] == r["label_2"] != r["label"] and r["label_1"] and r["label"]:
                problems.append(f"{r['id']}: both people chose '{r['label_1']}', but the label is '{r['label']}'")
            if r["label_1"] != r["label_2"] and not r.get("settled_by"):
                problems.append(f"{r['id']}: the two labels differ and settled_by is empty")
        if kind == "fusion":
            grouped = _fusion_media(folder, rows, files, problems)
        field = "passage" if kind == "passages" else "claim"
        copies = list(pairs(kind, rows))
        ok = lambda *some: any(x.get("similar_checked") for x in some)  # noqa: E731
        for a, b in copies:
            x, y = rows[a], rows[b]
            same = words(x[field]) == words(y[field])
            text = f"{x['id']} and {y['id']} have {'' if same else 'almost '}the same text"
            # The same passage on another page, or the same claim with another picture, is a fair case. It is measured, not refused.
            if same and (kind == "claims" or kind == "passages" and (x["claim_id"], x["source_url"]) == (y["claim_id"], y["source_url"])):
                problems.append(text)
            elif kind == "claims" and not ok(rows[a], rows[b]):
                problems.append(text + ". A person must look and write a reason in similar_checked, or remove one")
            else:
                notes.append(text)
        copies = copies if kind != "claims" else [(a, b) for a, b in copies if not ok(rows[a], rows[b])]
        texts, unread = used_texts(kind)
        problems += unread
        old = [(name, t, marks("passages" if kind == "passages" else "claims", t)) for name, t in texts]
        for r in rows:
            own = marks("passages" if kind == "passages" else "claims", r[field])
            if hit := next(((name, t) for name, t, m in old if alike("passages" if kind == "passages" else "claims", own, m)), None):
                same = words(hit[1]) == words(r[field])
                (notes if ok(r) and not same else problems).append(f"{r['id']}: {'the same as' if same else 'very similar to'} used data '{hit[0]}'")
    family = families(kind, grouped, copies)
    where = defaultdict(set)
    for f, r in zip(family, rows):
        where[f].add(r["split"])
    problems += [f"related records of {f} are in several splits: {', '.join(sorted(s))}" for f, s in where.items() if len(s) > 1]

    sha = review.digest([kind, sorted(rows, key=lambda r: json.dumps(r, sort_keys=True)), files])
    problems += [f"this dataset is registered as used: {e['used_for']}" for e in json.loads((BENCH / "used_data.json").read_text(encoding="utf-8")) if e.get("sha256") == sha]
    versions = table(BENCH / "dataset_versions.csv")[1]
    frozen = [v for v in versions if (v["name"], v["version"]) == (card.get("name"), card.get("version"))]
    if any(v["sha256"] != sha for v in frozen):
        problems.append(f"{card['name']} {card['version']} was frozen with other content. Use a new version")
    if card.get("purpose") == "independent" and folder.resolve().is_relative_to(ROOT) and not git("check-ignore", "-q", str(folder.resolve()))[0]:
        problems.append("Git does not ignore this folder, so labels could be published. Keep it in research/datasets/benchmark/")
    return result | {
        "sha256": sha, "frozen": bool(frozen), "problems": problems, "notes": notes,
        "excluded": [{"id": r["id"], "reason": "people could not decide on a label"} for r in rows if r["label"] == "cannot_decide"],
        "splits": dict(Counter(r["split"] for r in rows)), "labels": dict(Counter(r["label"] for r in rows)), "groups": len(set(family)), "families": family,
    }


def _fusion_media(folder: Path, rows: list[dict], files: list, problems: list) -> list[dict]:
    """The media of the cases are listed in media.csv and meet the same rules as a media set. Returns the cases with the groups of their media."""
    problems += [f"{r['id']}: neither claim nor media" for r in rows if not r["claim"] and not r["media_ids"]]
    if not any(r["media_ids"] or r["media_types"] for r in rows):
        return rows
    if not (folder / "media.csv").is_file():
        problems.append("media.csv is missing. It lists the files that media_ids names")
        return rows
    listed = _manifest(folder / "media.csv")
    problems += [f"media.csv, {p}" for p in media_eval.check(listed) + _media_overlap(listed, files)]
    by_id, out = {m["id"]: m for m in listed}, []
    for r in rows:
        ids = many(r["media_ids"])
        problems += [f"{r['id']}: media.csv has no '{m}'" for m in ids if m not in by_id]
        own = [by_id[m] for m in ids if m in by_id]
        problems += [f"{r['id']} is in '{r['split']}', its file {m['id']} in '{m['split']}'" for m in own if m["split"] != r["split"]]
        if len(own) == len(ids) and {m["media_type"] for m in own} != set(many(r["media_types"])):
            problems.append(f"{r['id']}: media_types does not match the files")
        out.append({**r, "group": ";".join([r["group"], *(m["group"] for m in own)])})
    return out


def _manifest(path: Path) -> list[dict]:
    try:
        table(path)
        return media_eval.load(path)
    except (OSError, ValueError, SystemExit) as exc:
        raise Refused(f"{path.name} cannot be read: {exc}") from exc


def _media_overlap(rows: list[dict], files: list) -> list[str]:
    old, out = used_media(), []
    by_digest = {digest: name for name, digest, _ in old}
    for r in rows:
        try:
            digest, hashes = media_eval.fingerprints(r["file"], r["media_type"])
        except Exception:  # media_eval.check has listed it
            continue
        files.append(digest)
        name = by_digest.get(digest) or next((n for n, _, h in old for mine in hashes if h is not None and (h ^ mine).bit_count() <= media_eval.NEAR_BITS), None)
        if name:
            out.append(f"{r['id']}: {'the same file as' if digest in by_digest else 'looks like'} used data '{name}'")
    return out


# --- figures ----------------------------------------------------------------------------------------------------------


def share(rows: list[dict], hit) -> dict:
    count, of, groups = sum(map(bool, map(hit, rows))), len(rows), len({r["family"] for r in rows})
    if not of:
        return {"value": None, "count": 0, "of": 0}
    return {"value": round(count / of, 4), "count": count, "of": of, "groups": groups, "range_95": media_eval.wilson(count / of * groups, groups), "few": of < FEW_ITEMS}


def resampled(rows: list[dict], figures, seed: int, rounds: int) -> dict:
    """figures(rows) -> name: value or None."""
    by_family = defaultdict(list)
    for r in rows:
        by_family[r["family"]].append(r)
    groups, rng, draws = [by_family[k] for k in sorted(by_family)], random.Random(seed), defaultdict(list)
    if len(groups) >= FEW_GROUPS:
        for _ in range(rounds):
            for k, v in figures([r for g in rng.choices(groups, k=len(groups)) for r in g]).items():
                if v is not None:
                    draws[k].append(v)
    out = {}
    for k, v in figures(rows).items():
        s = sorted(draws[k])
        out[k] = {"value": None if v is None else round(v, 4), "range_95": [round(s[int(len(s) * q)], 4) for q in (0.025, 0.975)] if v is not None and s and s[0] != s[-1] else None, "few": len(rows) < FEW_ITEMS}
    return out


def f1s(rows: list[dict], names: tuple) -> dict:
    truth, said, both = Counter(r["truth"] for r in rows), Counter(r["said"] for r in rows), Counter(r["truth"] for r in rows if r["truth"] == r["said"])
    each = {n: 2 * both[n] / (truth[n] + said[n]) if truth[n] else None for n in names}
    present = [v for v in each.values() if v is not None]
    return {**{f"f1 {n}": v for n, v in each.items()}, "macro_f1": sum(present) / len(present) if present else None}


def classes(rows: list[dict], names: tuple, seed: int, rounds: int, excluded: int = 0) -> dict:
    """rows: truth, said, family."""
    ranged = resampled(rows, lambda some: f1s(some, names), seed, rounds)
    right = sum(r["truth"] == r["said"] for r in rows)
    return {
        "confusion": {t: {s: sum((r["truth"], r["said"]) == (t, s) for r in rows) for s in names} for t in names},
        "accuracy": share(rows, lambda r: r["truth"] == r["said"]), "macro_f1": ranged["macro_f1"],
        **({"accuracy_if_unanswered_is_wrong": round(right / (len(rows) + excluded), 4)} if excluded else {}),
        "by_label": {n: {
            "labelled": sum(r["truth"] == n for r in rows), "precision": share([r for r in rows if r["said"] == n], lambda r: r["truth"] == n),
            "recall": share([r for r in rows if r["truth"] == n], lambda r: r["said"] == n), "f1": ranged[f"f1 {n}"],
            f"false_{n}": share([r for r in rows if r["truth"] != n], lambda r: r["said"] == n),
        } for n in names},
    }


def agreement(rows: list[dict]) -> dict:
    """Between the two people, before they settled their differences."""
    return review.kappa([(r["label_1"], r["label_2"]) for r in rows]) if rows else {}


def score_claims(rows, seed, rounds, unanswered) -> dict:
    checkable = [r for r in rows if r["truth"] != "not_verifiable"]
    decided = [r for r in checkable if r["said"] in OUTCOMES[:3]]
    return {
        "outcomes": classes(rows, OUTCOMES, seed, rounds, unanswered),
        "checkable_claims": {"coverage": share(checkable, lambda r: r["said"] in OUTCOMES[:3]), "accuracy_when_decided": share(decided, lambda r: r["truth"] == r["said"])},
        "accuracy_by_topic": {t: share([r for r in rows if r["topic"] == t], lambda r: r["truth"] == r["said"]) for t in sorted({r.get("topic", "") for r in rows}) if t},
    }


def score_passages(rows, seed, rounds, unanswered) -> dict:
    names, out = ("support", "contradiction", "not evidence"), {}
    for title, indirect in (("only_direct_counts_as_evidence", False), ("indirect_counts_as_evidence", True)):
        part = [{**r, "truth": gold(r["label"], indirect) or "not evidence", "said": READ[r["said"]] or "not evidence"} for r in rows]
        is_evidence, counted = lambda r: r["truth"] != "not evidence", lambda r: r["said"] != "not evidence"  # noqa: E731
        out[title] = {
            "relevance_precision": share([r for r in part if counted(r)], is_evidence), "relevance_recall": share([r for r in part if is_evidence(r)], counted),
            "kept_out_when_not_evidence": share([r for r in part if not is_evidence(r)], lambda r: not counted(r)), "sides": classes(part, names, seed, rounds, unanswered),
        }
    used = lambda r: READ[r["said"]] is not None  # noqa: E731
    by_claim = defaultdict(list)
    for r in rows:
        if r.get("origin") and r.get("independence_group"):
            by_claim[r["claim_id"]].append(r)
    couples = [{"family": a["family"], "copy": a["origin"] == b["origin"], "joined": a["independence_group"] == b["independence_group"]}
               for part in by_claim.values() for n, a in enumerate(part) for b in part[:n]]
    return {
        **out, "answers_by_label": {k: dict(Counter(r["said"] for r in rows if r["label"] == k)) for k in sorted({r["label"] for r in rows})},
        "counted_by_directness": {k: share([r for r in rows if r["label"].startswith(k)], used) for k in ("direct", "indirect")},
        "counted_despite_mismatch": {m: share([r for r in rows if r.get("mismatch") == m], used) for m in ("subject", "event", "date")},
        "copies_of_one_report": {"found": share([c for c in couples if c["copy"]], lambda c: c["joined"]), "joined_rightly": share([c for c in couples if c["joined"]], lambda c: c["copy"])},
    }


def score_fusion(rows, seed, rounds, unanswered, variants) -> dict:
    names = tuple(ASSESSMENTS)
    warns = {
        "fusion": lambda r: r["said"] in CONCERNS, "claim_part": lambda r: r.get("claim_outcome") in ("contradicted", "mixed"),
        "media_part": lambda r: r.get("media_verdict") in media_eval.FLAGGED, "match_part": lambda r: r.get("match") == "unrelated",
    }
    warns["any_part"] = lambda r: any(warns[p](r) for p in ("claim_part", "media_part", "match_part"))
    truth = lambda r: r["truth"] in CONCERNS  # noqa: E731
    right = {p: (lambda r, w=w: w(r) == truth(r)) for p, w in warns.items()}

    def compare(part):
        better = sum(right["fusion"](r) and not right[part](r) for r in rows)
        worse = sum(right[part](r) and not right["fusion"](r) for r in rows)
        p = None
        if better + worse and len({r["family"] for r in rows}) == len(rows):
            from scipy.stats import binomtest

            p = round(float(binomtest(better, better + worse).pvalue), 4)
        return {"only_fusion_right": better, f"only_{part}_right": worse, "mcnemar_p": p, **({"note": "No p-value: some cases are related."} if better + worse and p is None else {})}

    def shape(r):
        kinds = many(r["media_types"])
        return ("several media" if len(many(r["media_ids"])) > 1 else kinds[0] if kinds else "no media") + (" and claim" if r["claim"] else ", no claim")

    whole, removed = {r["id"]: r for r in rows}, defaultdict(list)
    for v in variants:
        if v["id"] in whole:
            removed[v["variant"]].append({**whole[v["id"]], "after": v["prediction"], "after_level": v["support_level"]})
    level = lambda x: LEVELS.index(x) if x in LEVELS else 0  # noqa: E731
    return {
        "assessments": classes(rows, names, seed, rounds, unanswered),
        "by_parts_present": {s: share([r for r in rows if shape(r) == s], lambda r: r["truth"] == r["said"]) for s in sorted(map(shape, rows)) if s},
        "warning_or_not": {p: {"accuracy": share(rows, right[p]), "found": share([r for r in rows if truth(r)], w), "false_warning": share([r for r in rows if not truth(r)], w)} for p, w in warns.items()},
        "fusion_against": {p: compare(p) for p in warns if p != "fusion"},
        "part_removed": {v: {
            "assessment_changed": share(part, lambda r: r["after"] != r["said"]),
            "more_certain_with_less_evidence": share(part, lambda r: level(r["after_level"]) > level(r["support_level"])),
            "accuracy_before": share(part, lambda r: r["said"] == r["truth"]), "accuracy_after": share(part, lambda r: r["after"] == r["truth"]),
        } for v, part in sorted(removed.items())},
        "uncertainty": {
            "coverage": share(rows, lambda r: r["said"] != "insufficient_evidence"),
            "accuracy_when_decided": share([r for r in rows if r["said"] != "insufficient_evidence"], lambda r: r["said"] == r["truth"]),
            "accuracy_by_support_level": {k: share([r for r in rows if r.get("support_level") == k], lambda r: r["said"] == r["truth"]) for k in LEVELS},
        },
    }


def score_media(rows, seed, rounds, unanswered) -> dict:
    out = {}
    for kind in sorted({r["media_type"] for r in rows}):
        part = [{**r, "verdict": r["said"], "outcome": media_eval.outcome(r["truth"], r["said"])} for r in rows if r["media_type"] == kind]
        flagged, made = lambda r: r["said"] in media_eval.FLAGGED, lambda r: r["truth"] != "genuine"  # noqa: E731
        some = ("precision_in_this_set", "f1_in_this_set", "roc_auc")
        whole = media_eval.metrics(part, 0.05)
        out[kind] = {
            "figures": whole, "recall": share([r for r in part if made(r)], flagged), "false_positive_rate": share([r for r in part if not made(r)], flagged),
            **resampled(part, lambda x: {k: v for k, v in media_eval.metrics(x, 0.05).items() if k in some}, seed, rounds),
            "by_method": {m: share([r for r in part if r["method"] == m], flagged) for m in sorted({r["method"] for r in part if r["method"]})},
            "false_positive_rate_by_source": {s: share([r for r in part if r["source"] == s and not made(r)], flagged) for s in sorted({r["source"] for r in part if not made(r)})},
        }
    return out


# --- score ------------------------------------------------------------------------------------------------------------


def answers(path: Path, kind: str, ids: set[str]) -> tuple[dict, dict, list[dict], list[dict]]:
    """Answer card, usable answers by id, unusable ones with a reason, and fusion answers with a part removed."""
    card_path = path.with_suffix(".json")
    try:
        card = json.loads(card_path.read_text(encoding="utf-8"))
        names, rows = table(path)
    except (OSError, ValueError) as exc:
        raise Refused(f"the answers need a table and a card with the same name ({card_path.name}): {exc}") from exc
    if missing := [k for k in ANSWER_CARD if not card.get(k)]:
        raise Refused(f"{card_path.name}: no {', '.join(missing)}")
    column = "verdict" if kind == "media" else "prediction"
    needed = {"id", column} | ({"variant", "support_level", "claim_outcome", "media_verdict", "match"} if kind == "fusion" else {"score"} if kind == "media" else set())
    if missing := needed - set(names):
        raise Refused(f"{path.name}: no column {', '.join(sorted(missing))}")
    keys = Counter((r["id"], r.get("variant", "")) for r in rows)
    if twice := [" ".join(k).strip() for k, n in keys.items() if n > 1]:
        raise Refused(f"several answers for: {', '.join(twice)}")
    if strange := sorted({r["id"] for r in rows} - ids):
        raise Refused(f"answers for unknown records: {', '.join(strange)}")
    good, bad, variants = {}, [], []
    for r in rows:
        if r.get("research_complete", "yes") != "yes":
            why = "research did not finish"
        elif r[column] not in KINDS[kind][2]:
            why = f"no valid answer ('{r[column]}')"
        elif kind == "fusion" and r["support_level"] not in LEVELS:
            why = f"support_level is '{r['support_level']}'"
        elif kind == "media" and not re.fullmatch(r"[\d.eE+-]+", r["score"]):
            why = f"score is '{r['score']}'"
        else:
            why = ""
        if why:
            bad.append({"id": r["id"], **({"variant": r["variant"]} if r.get("variant") else {}), "reason": why})
        elif kind == "fusion" and r["variant"] != "complete":
            variants.append(r)
        else:
            good[r["id"]] = r
    return card, good, bad, variants


def _may_open(found: dict, registration: Path | None, opened_by: str | None, reason: str | None) -> str:
    if not found["frozen"]:
        raise Refused("freeze this dataset version before the test")
    if not registration or not opened_by or not reason:
        raise Refused("a test needs --registration, --opened-by and --reason")
    path = registration.resolve()
    if not path.is_file() or not path.is_relative_to((BENCH / "registrations").resolve()):
        raise Refused("the registration must be a file in research/benchmark/registrations")
    name = path.relative_to(ROOT.resolve()).as_posix() if path.is_relative_to(ROOT.resolve()) else path.name
    if not git("ls-files", "--error-unmatch", str(path))[0] or git("status", "--porcelain", "--", str(path))[1]:
        raise Refused("commit the registration first, so that the plan is older than the result")
    if found["sha256"] not in path.read_text(encoding="utf-8"):
        raise Refused("the registration does not name the SHA-256 of this dataset")
    return name


def score(folder: Path, split: str, predictions: Path, out: Path, registration: Path | None = None, opened_by: str | None = None, reason: str | None = None,
          seed: int = SEED, rounds: int = ROUNDS) -> dict:
    out = out.resolve()
    if out.suffix != ".json" or out.exists() or out.with_suffix(".md").exists():
        raise Refused("name a new .json file with --out. Earlier results are never overwritten")
    found = audit(folder)
    if found["problems"]:
        raise Refused("\n".join(found["problems"]) + f"\n{len(found['problems'])} problems. Nothing was scored")
    card, _, rows = load(folder)
    kind, invented = found["kind"], found["purpose"] == "synthetic"
    if invented and out.is_relative_to((BENCH / "results").resolve()):
        raise Refused("results for invented data do not belong in research/benchmark/results")
    rows = [{**r, "family": f} for r, f in zip(rows, found["families"])]
    answer_card, good, bad, variants = answers(predictions, kind, {r["id"] for r in rows})
    wanted = [r for r in rows if r["split"] == split]
    if not wanted:
        raise Refused(f"no records in the split '{split}'")
    if kind == "fusion" and (alone := sorted({v["id"] for v in variants} - set(good) - {b["id"] for b in bad})):
        raise Refused(f"answers with a part removed but none for the complete case: {', '.join(alone)}")

    plan, openings = None, []
    if split == "test" and not invented:
        plan = _may_open(found, registration, opened_by, reason)
        openings = [r for r in table(BENCH / "test_use_log.csv")[1] if r["set_sha256"] == found["sha256"]]
        append(BENCH / "test_use_log.csv", {  # before anything is counted, so that a failed run is on record too
            "date": datetime.now(timezone.utc).isoformat(timespec="seconds"), "set_name": f"{card['name']} {card['version']}", "set_sha256": found["sha256"], "registration": plan,
            "code_commit": git("rev-parse", "HEAD")[1], "opened_by": opened_by, "reason": reason, "result_file": out.name})

    undecided = {e["id"] for e in found["excluded"]}
    labelled = [r for r in wanted if r["id"] not in undecided]
    why = {b["id"]: b["reason"] for b in bad if b.get("variant") in (None, "complete")}
    unanswered = [{"id": r["id"], "reason": why.get(r["id"], "no answer")} for r in labelled if r["id"] not in good]
    ready = [{**good[r["id"]], **r, "truth": r["label"], "said": good[r["id"]]["verdict" if kind == "media" else "prediction"]} for r in labelled if r["id"] in good]
    if not ready:
        raise Refused("no record has both a label and a usable answer")
    extra = ([v for v in variants],) if kind == "fusion" else ()
    figures = {"claims": score_claims, "passages": score_passages, "fusion": score_fusion, "media": score_media}[kind](ready, seed, rounds, len(unanswered), *extra)
    result = {
        "status": "SYNTHETIC: invented records that test the tool. Not a measurement of the app" if invented else f"independent {split} set" if split == "test" else f"{split} set, not an independent test",
        "dataset": {k: found[k] for k in ("name", "version", "kind", "purpose", "sha256")} | {k: card[k] for k in ("source", "licence", "collected_how", "labels_made_by")},
        "split": split, "registration": plan, "earlier_openings_of_this_test_set": len(openings),
        "counts": {"in_split": len(wanted), "scored": len(ready), "groups": len({r["family"] for r in ready}), "without_usable_answer": len(unanswered), "undecided_by_people": len(wanted) - len(labelled)},
        "excluded": [e for e in found["excluded"] if e["id"] in {r["id"] for r in wanted}] + unanswered + [b for b in bad if b.get("variant") not in (None, "complete")], "notes": found["notes"],
        **({} if kind == "media" else {"agreement_between_people": agreement(wanted)}), "figures": figures, "definitions": DEFINITIONS,
        "answers": {**{k: answer_card[k] for k in ANSWER_CARD}, "sha256": hashlib.sha256(predictions.read_bytes()).hexdigest()},
        "run": {"tool": VERSION, "tool_sha256": hashlib.sha256(Path(__file__).read_text(encoding="utf-8").encode()).hexdigest(), "code_commit": git("rev-parse", "HEAD")[1], "uncommitted_changes": bool(git("status", "--porcelain", "--untracked-files=no")[1]),
                "seed": seed, "rounds": rounds, "python": platform.python_version(), "system": platform.platform(), "at": datetime.now(timezone.utc).isoformat(timespec="seconds")},
        "records": [{"id": r["id"], "family": r["family"], "label": r["truth"], "answer": r["said"]} for r in ready],  # no texts: they belong to others and may be private
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    for path, text in ((out, json.dumps(result, indent=1, ensure_ascii=False)), (out.with_suffix(".md"), page(result))):
        with open(path, "x", encoding="utf-8", newline="\n") as f:
            f.write(text + "\n")
    return result


def page(r: dict) -> str:
    d, c = r["dataset"], r["counts"]
    lines = [f"# {d['name']} {d['version']}: {d['kind']}, {r['split']}", "", f"**{r['status']}**", "", f"{c['scored']} of {c['in_split']} records scored, in {c['groups']} independent groups. "
             f"{c['without_usable_answer']} without a usable answer, {c['undecided_by_people']} undecided by people.", "", "| Figure | Value | 95% range | Count |", "|---|---|---|---|"]

    def walk(name, x):
        if isinstance(x, dict) and "value" in x:
            if x["value"] is not None or not x.get("of", 1):
                span = " to ".join(map(str, x["range_95"])) if x.get("range_95") else "none"
                lines.append(f"| {name} | {'no records' if x['value'] is None else x['value']} | {span if x['value'] is not None else ''} | {str(x['count']) + ' of ' + str(x['of']) if 'of' in x else ''}{' (few)' if x.get('few') else ''} |")
        elif isinstance(x, dict):
            for k, v in x.items():
                if k not in ("confusion", "answers_by_label", "figures"):
                    walk(f"{name}, {k}" if name else k, v)
        elif x is not None:
            lines.append(f"| {name} | {x} | | |")

    walk("", ({"agreement between people": r["agreement_between_people"]} if r.get("agreement_between_people") else {}) | r["figures"])
    lines += ["", "## Records left out", "", *([f"- {e['id']}{' (' + e['variant'] + ')' if e.get('variant') else ''}: {e['reason']}" for e in r["excluded"]] or ["None."]), "", "## How to read this", "",
              *(f"- **{k}:** {v}" for k, v in r["definitions"].items()), "", "## Run", "", f"- Dataset SHA-256: `{d['sha256']}`", f"- Answers SHA-256: `{r['answers']['sha256']}`",
              f"- Models: {json.dumps(r['answers']['models'])}", f"- App version: `{r['answers']['code_commit']}`, answers made {r['answers']['made_at']}", *(f"- {k}: {v}" for k, v in r["run"].items())]
    return "\n".join(str(x).replace("\n", " ") for x in lines)


# --- versions ---------------------------------------------------------------------------------------------------------


def freeze(folder: Path) -> str:
    found = audit(folder)
    if found["problems"]:
        raise Refused("\n".join(found["problems"]))
    if found["purpose"] == "synthetic":
        raise Refused("invented data is not frozen or registered")
    if not found["frozen"]:
        append(BENCH / "dataset_versions.csv", {k: found[k] for k in ("name", "version", "kind", "sha256", "records")} | {"frozen_on": datetime.now(timezone.utc).date().isoformat()})
    return found["sha256"]


def register(folder: Path, used_for: str):
    """After a set has led to a change, it is development data for ever."""
    found = audit(folder)
    if not found["sha256"] or found["purpose"] == "synthetic":
        raise Refused("only a readable, real dataset can be registered")
    path = BENCH / "used_data.json"
    entries = json.loads(path.read_text(encoding="utf-8"))
    if any(e.get("sha256") == found["sha256"] for e in entries):
        raise Refused("already registered")
    if found["kind"] == "media":
        rows = media_eval.load(folder / "records.csv")
        new = [(r["id"], *media_eval.fingerprints(r["file"], r["media_type"])) for r in rows]
        used_media()  # refuses when the list is missing
        for i, digest, hashes in new:
            for h in hashes or [None]:
                append(BENCH / "used_media.csv", {"name": f"{found['name']} {found['version']}/{i}", "sha256": digest, "picture_hash": "" if h is None else f"{h:016x}"})
    where = folder.resolve()
    entries.append({"name": f"{found['name']} {found['version']}", "used_for": used_for, "sha256": found["sha256"], "read": "dataset",
                    "path": where.relative_to(ROOT).as_posix() if where.is_relative_to(ROOT) else str(where),
                    "compare": {"passages": ["claims", "passages", "fusion"], "claims": ["claims", "fusion"], "fusion": ["claims", "fusion"], "media": []}[found["kind"]]})
    path.write_text(json.dumps(entries, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = p.add_subparsers(dest="command", required=True)
    for name in ("check", "freeze", "score", "register", "hash-media"):
        c = commands.add_parser(name)
        if name != "hash-media":
            c.add_argument("dataset", type=Path)
        if name in ("check", "score"):
            c.add_argument("--out", type=Path, required=name == "score")
        if name == "score":
            c.add_argument("--split", choices=("validation", "test"), required=True)
            c.add_argument("--predictions", type=Path, required=True)
            c.add_argument("--registration", type=Path)
            c.add_argument("--opened-by", help="a code, not a name: the log is public")
            c.add_argument("--reason")
            c.add_argument("--seed", type=int, default=SEED)
        if name == "register":
            c.add_argument("--used-for", required=True)
    a = p.parse_args()
    try:
        if a.command == "check":
            found = audit(a.dataset)
            found.pop("families")
            text = json.dumps(found, indent=1, ensure_ascii=False)
            if a.out:
                with open(a.out, "x", encoding="utf-8", newline="\n") as f:
                    f.write(text + "\n")
            print(text)
            if found["problems"]:
                raise SystemExit(1)
        elif a.command == "freeze":
            print("frozen, SHA-256", freeze(a.dataset))
        elif a.command == "score":
            r = score(a.dataset, a.split, a.predictions, a.out, a.registration, a.opened_by, a.reason, a.seed)
            print(r["status"], r["counts"], f"written to {a.out} and {a.out.with_suffix('.md').name}", sep="\n")
        elif a.command == "register":
            register(a.dataset, a.used_for)
            print("registered as used")
        else:
            hash_media()
    except FileExistsError as exc:
        raise SystemExit(f"Refused: {exc.filename} exists and is never overwritten")
    except Refused as exc:
        raise SystemExit(f"Refused: {exc}")


if __name__ == "__main__":
    main()
