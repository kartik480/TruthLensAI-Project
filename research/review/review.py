"""Human review of claims and evidence passages. The tool organises the work; only people decide.

Answers go into an append-only log in which each entry holds the hash of the one before it, so a later change or removal
is detected. Someone could still rewrite a whole log: publish the last hash to make that visible. No software can prove
that a person, not an AI, made a choice.

    python research/review/review.py reviewer R1 --name "Name" --agreed-rules 44fc121a7630 --seen-ai-labels yes
    python research/review/review.py build practice R1         # also: claims, passages
    python research/review/review.py import answers.json
    python research/review/review.py status
    python research/review/review.py agreement claims
    python research/review/review.py report claims             # what they differ on or are unsure about
    python research/review/review.py discuss claims            # page of the differences, once everyone has finished
    python research/review/review.py release claims 1.0.0
    python research/review/review.py verify
    python research/review/review.py --self-test

Reviewer names, pages, passage text and the passage log stay in research/datasets/review, which Git ignores.
"""

import argparse
import csv
import hashlib
import json
import os
import random
import re
import shutil
import sqlite3
import tempfile
from collections import Counter
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESEARCH = HERE.parent
RULES, TEMPLATE = HERE / "RULES.md", HERE / "page.html"
CLAIMS_CSV = RESEARCH / "claim_eval.original.csv"
PASSAGES_DB = RESEARCH.parent / "storage" / "eval-provisional" / "truthlens.db"
SOURCES = {  # the files the items come from; a changed file would silently change what was reviewed
    "claims": (CLAIMS_CSV, "8f98e1e2c1b68439211e04eaaf5c3be2e67e5ea128629cd86101671df8b0aa40"),
    "passages": (PASSAGES_DB, "2d757fabb718d110cdea6828ec50ace93ffc73db604636647fd0c02a1be5cb2f"),
}
# Invented claims and passages. Nothing in them may come from the real review.
SOURCES["practice"] = (HERE / "practice.json", "33f18135e382cb7912f6392eef8ebb79d7e904ee59482ba6831d46b55590489d")
SEED, NEUTRAL_SAMPLE = 11, 100
QUALIFYING = ("official", "peer_reviewed", "fact_checker", "established_news", "reference")
SOURCE_TYPES = QUALIFYING + ("preprint", "user_generated", "unknown")
POLAR = ("direct_support", "indirect_support", "direct_contradiction", "indirect_contradiction")
DECISIONS = {
    "claims": ("supported", "contradicted", "mixed", "inconclusive", "not_verifiable", "cannot_decide"),
    "passages": POLAR + ("unrelated", "insufficient", "cannot_decide"),
}
DECISIONS["practice"] = DECISIONS["passages"]
FLAGS = ("heading_only", "joined_fragments", "quotes_claim", "outside_knowledge", "opened_page")
FIELDS = ("decision", "certainty", "notes", "sources", "key_words", "flags")
STAMP = re.compile(r"\d{4}-\d\d-\d\dT[\d:.]+(Z|[+-]\d\d:\d\d)")


class Refused(Exception):
    """The files were left unchanged."""


def digest(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def text_hash(path: Path) -> str:
    return hashlib.sha256(path.read_text(encoding="utf-8").encode()).hexdigest()  # same for LF and CRLF checkouts


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.suffix == ".db" else text_hash(path)


def write(path: Path, text: str):
    """Replace the file in one step, so stopping mid-write cannot damage it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".tmp")
    part.write_text(text, encoding="utf-8", newline="\n")
    os.replace(part, path)


# --- what is reviewed ---------------------------------------------------------------------------------------------


def claim_items(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        return [{"id": f"claim-{line:03}", "claim": row["claim"]} for line, row in enumerate(csv.DictReader(f), 2)]


def _passage_rows(path: Path) -> list[dict]:
    db = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro&immutable=1", uri=True)
    db.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in db.execute(
            "SELECT e.id, c.text AS claim, e.excerpt AS passage, e.rating, s.title, s.url, s.publisher, s.published_at AS published, "
            "s.date_kind, e.relation, json_extract(s.quality, '$.tier') AS tier "
            "FROM claim_evidence e JOIN claims c ON c.id = e.claim_id JOIN claim_sources s ON s.id = e.source_id ORDER BY e.id")]
    finally:
        db.close()


def passage_groups(rows: list[dict]) -> dict[str, list[dict]]:
    """used: read as for or against and able to change an outcome. sampled: a random part of the other qualifying ones."""
    counts = [r for r in rows if r["tier"] in QUALIFYING]
    used = [r for r in counts if r["relation"] in ("supports", "contradicts")]
    neutral = [r for r in counts if r["relation"] not in ("supports", "contradicts")]
    sampled = random.Random(SEED).sample(neutral, min(NEUTRAL_SAMPLE, len(neutral)))
    return {"used": used, "neutral": neutral, "sampled": sampled}


def shared_text(practice: list[dict], claims: list[str], rows: list[dict]) -> list[str]:
    """Practice items that repeat five or more words in a row from a real claim, passage or title."""
    def runs(*texts):
        for text in texts:
            words = re.findall(r"\w+", (text or "").casefold())
            yield from (tuple(words[n:n + 5]) for n in range(max(1, len(words) - 4)) if words)

    real = set(runs(*claims, *(r[k] for r in rows for k in ("claim", "passage", "title"))))
    return [i["id"] for i in practice if real & set(runs(i["claim"], i["passage"]))]


def passage_items(rows: list[dict]) -> list[dict]:
    """Only what a reviewer may see: never the app's reading, its scores, the source type or the group."""
    shown = ("claim", "passage", "rating", "title", "url", "publisher", "published", "date_kind")
    items = [{"id": f"passage-{r['id']}", **{k: r[k] for k in shown}} for r in rows]
    # One claim at a time is faster to read; the order inside a claim must not hint at the app's reading.
    claims = sorted({i["claim"] for i in items})
    order = {c: n for n, c in enumerate(random.Random(SEED).sample(claims, len(claims)))}
    return sorted(items, key=lambda i: (order[i["claim"]], digest([SEED, i["id"]])))


class Review:
    """One set of review files. The self-test points these paths at a temporary folder."""

    def __init__(self, private: Path = RESEARCH / "datasets" / "review", public: Path = HERE, releases: Path = RESEARCH / "releases", items: dict | None = None):
        self.private, self.public, self.releases, self._items = private, public, releases, items or {}
        self.rules = text_hash(RULES)

    def items(self, dataset: str) -> dict[str, dict]:
        if dataset not in self._items:
            path, expected = SOURCES[dataset]
            if not path.is_file() or file_hash(path) != expected:
                raise Refused(f"{path.name} is missing or has changed, so it is not what was planned for review")
            if dataset == "claims":
                self._items[dataset] = claim_items(path)
            elif dataset == "practice":
                self._items[dataset] = json.loads(path.read_text(encoding="utf-8"))
            else:
                groups = passage_groups(_passage_rows(path))
                self._items[dataset] = passage_items(groups["used"] + groups["sampled"])
        return {i["id"]: i for i in self._items[dataset]}

    # --- people ---------------------------------------------------------------------------------------------------

    def people(self) -> dict[str, dict]:
        path = self.private / "reviewers.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}

    def add_person(self, code: str, name: str, seen: bool, agreed_rules: str, exposure: list[str] | None = None):
        """Call this only with what the person wrote themselves. exposure: their answers to the four questions."""
        people = self.people()
        if len(agreed_rules) < 12 or not self.rules.startswith(agreed_rules):
            raise Refused(f"the person must confirm the current rules, fingerprint {self.rules[:12]}")
        if not seen and exposure != ["no"] * 4:
            raise Refused("'no' needs all four exposure questions answered 'no'. Otherwise record 'yes'")
        if not re.fullmatch(r"R\d{1,2}", code) or not name.strip():
            raise Refused("use a code such as R1 and give a name")
        if code in people or name.strip().casefold() in (p["name"].casefold() for p in people.values()):
            raise Refused("that code or person is already registered")
        write(self.private / "reviewers.json", json.dumps({**people, code: {"name": name.strip(), "seen_ai_labels": seen, "exposure_answers": exposure, "agreed_rules_sha256": self.rules}}, indent=2, ensure_ascii=False))

    # --- the log --------------------------------------------------------------------------------------------------

    def log_path(self, dataset: str) -> Path:
        return (self.public if dataset == "claims" else self.private) / f"{dataset}.log.jsonl"

    def log(self, dataset: str) -> list[dict]:
        """Every entry, after checking the chain."""
        path, entries, before = self.log_path(dataset), [], None
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines() if path.exists() else [], 1):
            try:
                entry = json.loads(line)
                stored = entry.pop("sha256")
            except (ValueError, KeyError, AttributeError) as exc:
                raise Refused(f"{path.name} line {n} is damaged") from exc
            if entry.get("seq") != n or entry.get("prev_sha256") != before or digest(entry) != stored:
                raise Refused(f"{path.name} was changed at or before line {n}")
            before = stored
            entries.append({**entry, "sha256": stored})
        return entries

    def state(self, dataset: str) -> dict:
        """Everything is worked out from the log; no status is ever stored."""
        items, first, final = self.items(dataset), {}, {}
        for e in self.log(dataset):
            if e["item_id"] in items and e["item_sha256"] == digest(items[e["item_id"]]):  # else the item changed after the answer
                if e["step"] == "final":
                    final[e["item_id"]] = e
                else:
                    first.setdefault(e["reviewer"], {})[e["item_id"]] = e
        status = {}
        for i in items:
            answers = {r: a[i] for r, a in first.items() if i in a}
            status[i] = (
                "excluded" if i in final and final[i]["decision"] == "exclude" else "approved" if i in final
                else "pending" if not answers else "one_review" if len(answers) == 1
                else "disputed" if concerns(dataset, answers) else "approved"
            )
        return {"items": items, "first": first, "final": final, "status": status, "done": [r for r, a in first.items() if len(a) == len(items)]}

    # --- taking in answers ----------------------------------------------------------------------------------------

    def check(self, dataset: str, item: dict, a: dict, final: bool) -> list[str]:
        """Every reason this answer cannot be accepted."""
        decision, notes, sources = a["decision"], a["notes"], a["sources"]
        if final and decision == "exclude":
            return [] if notes.strip() else ["an exclusion needs a reason"]
        if decision not in DECISIONS[dataset] or final and decision == "cannot_decide":
            return [f"answer {decision!r} is not allowed"]
        problems = []
        if a["certainty"] not in ("sure", "unsure"):
            problems.append("say whether you are sure")
        if not notes.strip() and (final or a["certainty"] == "unsure" or decision in ("cannot_decide", "mixed")):
            problems.append("a note is required")
        if dataset == "claims":
            for n, s in enumerate(sources, 1):
                if s["stance"] not in ("for", "against", "looked"):
                    problems.append(f"source {n}: choose for, against or only looked")
                if not re.match(r"https?://[^\s/]+", s["url"]):
                    problems.append(f"source {n}: needs a web address")
                if s["type"] not in SOURCE_TYPES:
                    problems.append(f"source {n}: choose the kind of source")
                if s["published"] != "none shown" and not _real_date(s["published"]):
                    problems.append(f"source {n}: publication date must be YYYY, YYYY-MM, YYYY-MM-DD or 'none shown'")
                if len(s["read_on"]) != 10 or not _real_date(s["read_on"]):
                    problems.append(f"source {n}: add the date you read it")
                if s["stance"] != "looked" and not s["quote"].strip():
                    problems.append(f"source {n}: copy the exact words")
            stances = {s["stance"] for s in sources}
            for needed in {"supported": ["for"], "contradicted": ["against"], "mixed": ["for", "against"]}.get(decision, []):
                if needed not in stances:
                    problems.append(f"needs a source {needed} the claim")
            if decision == "not_verifiable" and not notes.strip():
                problems.append("explain why no reasonably available evidence could establish the claim or rule it out")
            if decision == "inconclusive" and not sources:
                problems.append("list where you looked")
        else:
            flat = lambda t: " ".join(t.split())  # noqa: E731
            words = flat(a["key_words"])
            if decision in POLAR and not words:
                problems.append("select the words that decided it")
            if words not in flat(" ".join((item["passage"], item["rating"] or ""))):
                problems.append("the selected words are not in the passage")
            if not set(a["flags"]) <= set(FLAGS):
                problems.append("unknown tick box")
        return problems

    def take(self, data: dict, one_person: bool = False) -> int:
        """Add one downloaded answer file to the log: all of it, or none of it. Returns the number of new entries."""
        try:
            dataset, reviewer, step, answers = data["dataset"], data["reviewer"], data["step"], data["answers"]
            participants = sorted(set(data["participants"])) if step == "final" else [reviewer]
            if data["rules_sha256"] != self.rules:
                raise Refused("the rules have changed since this page was built. Build a new page")
            if data["attested"] is not True:
                raise Refused("the reviewer did not confirm that they checked the answers themselves")
            if dataset not in DECISIONS or step not in ("independent", "final") or not answers:
                raise Refused("this is not an answer file from the review page")
        except (KeyError, TypeError) as exc:
            raise Refused(f"this is not an answer file from the review page ({exc})") from exc
        people = self.people()
        if unknown := {reviewer, *participants} - set(people):
            raise Refused(f"unknown reviewer: {', '.join(map(str, sorted(unknown, key=str)))}")
        log, state = self.log(dataset), self.state(dataset)
        items, reviewers = state["items"], set(state["first"])
        if any(e["rules_sha256"] != self.rules for e in log):
            raise Refused("earlier answers used other rules. Settle this before adding more")
        if step == "final":
            self._ready_to_discuss(state, one_person)
            if len(participants) < len(reviewers) or reviewer not in participants:
                raise Refused("a final answer needs the people who took part, including who wrote it down")
        elif state["final"] or len(state["done"]) >= 2:
            raise Refused("first answers are closed. Use the discussion page")
        elif len(reviewers | {reviewer}) > 2:
            raise Refused("two people have already started. A third person joins only the discussion")

        new, problems, seen = [], [], set()
        for n, a in enumerate(answers, 1):
            try:
                item, answer = items.get(a["item_id"]), {k: a[k] for k in FIELDS}
                shape = {**{k: str for k in ("decision", "certainty", "notes", "key_words")}, "sources": list, "flags": list}
                if any(not isinstance(answer[k], t) for k, t in shape.items()) or any(not isinstance(f, str) for f in answer["flags"]):
                    raise TypeError("wrong kind of value")
                answer["sources"] = [{k: s[k].strip() for k in ("stance", "url", "type", "published", "read_on", "quote", "reliability")} for s in answer["sources"]]
                if not STAMP.fullmatch(a["decided_at"]):
                    raise ValueError("no time")
                if item is None or a["item_sha256"] != digest(item) or a["item_id"] in seen:
                    problems.append(f"answer {n}: unknown, repeated or changed item {a['item_id']}")
                    continue
            except (KeyError, TypeError, ValueError, AttributeError) as exc:
                raise Refused(f"answer {n} is damaged ({exc!r})") from exc
            seen.add(a["item_id"])
            old = (state["final"] if step == "final" else state["first"].get(reviewer, {})).get(a["item_id"])
            if old and all(old[k] == answer[k] for k in FIELDS):
                continue  # the page exports everything each time
            wrong = self.check(dataset, item, answer, step == "final")
            if step == "final" and state["status"][a["item_id"]] == "approved" and not old and answer["decision"] != "exclude":
                wrong.append("both answers already agree")
            if old and old["decision"] != answer["decision"] and answer["notes"].strip() in ("", old["notes"].strip()):
                wrong.append("a changed answer needs a new note")
            problems += [f"{a['item_id']}: {w}" for w in wrong]
            new.append({"dataset": dataset, "item_id": a["item_id"], "item_sha256": a["item_sha256"], "item": item, "reviewer": reviewer, "seen_ai_labels": people[reviewer]["seen_ai_labels"], "step": step,
                        "participants": participants, **answer, "decided_at": a["decided_at"], "rules_sha256": self.rules, "attested": True,
                        "replaces": old["seq"] if old else None})
        if problems:
            raise Refused("nothing was imported:\n  " + "\n  ".join(problems[:20]) + (f"\n  and {len(problems) - 20} more" if len(problems) > 20 else ""))
        for entry in new:
            entry |= {"seq": len(log) + 1, "prev_sha256": log[-1]["sha256"] if log else None}
            log.append({**entry, "sha256": digest(entry)})
        if new:
            write(self.log_path(dataset), "".join(json.dumps(e, sort_keys=True, ensure_ascii=False) + "\n" for e in log))
        return len(new)

    def _ready_to_discuss(self, state: dict, one_person: bool):
        needed = 1 if one_person else 2
        if len(state["first"]) != needed or len(state["done"]) != needed:
            raise Refused(f"{'the reviewer' if one_person else 'both reviewers'} must finish every item first (finished: {', '.join(state['done']) or 'nobody'})")

    # --- pages ----------------------------------------------------------------------------------------------------

    def build(self, dataset: str, reviewer: str, step: str = "independent", one_person: bool = False) -> Path:
        if reviewer not in self.people():
            raise Refused(f"unknown reviewer: {reviewer}. Register with the reviewer command first")
        if self.people()[reviewer]["agreed_rules_sha256"] != self.rules:
            raise Refused(f"the rules changed after {reviewer} agreed to them")
        if dataset != "practice" and step == "independent":
            trained = self.state("practice")["done"]
            if reviewer not in trained or len(trained) < (1 if one_person else 2):
                raise Refused(f"{reviewer if one_person else 'both reviewers'} must finish the practice first (finished: {', '.join(trained) or 'nobody'})")
        items, both = list(self.items(dataset).values()), {}
        if step == "final":
            state = self.state(dataset)
            self._ready_to_discuss(state, one_person)
            both = {i: {r: {k: a[i][k] for k in FIELDS} for r, a in state["first"].items()} for i in state["items"]}
            items = [i for i in items if one_person or state["status"][i["id"]] in ("disputed", "excluded") or i["id"] in state["final"]]
            if not items:
                raise Refused("there is nothing to discuss")
        page = {
            "dataset": dataset, "reviewer": reviewer, "step": step, "rules_sha256": self.rules, "rules": RULES.read_text(encoding="utf-8"),
            "decisions": [d for d in DECISIONS[dataset] if step != "final" or d != "cannot_decide"] + ["exclude"] * (step == "final"),
            "polar": POLAR, "flags": FLAGS, "source_types": SOURCE_TYPES, "people": sorted(self.people()),
            "items": [{**i, "sha256": digest(i), **({"answers": both[i["id"]]} if both else {})} for i in items],
        }
        # "<" could close the script element that holds the data
        html = TEMPLATE.read_text(encoding="utf-8").replace("/*DATA*/null", json.dumps(page, ensure_ascii=False).replace("<", "\\u003c"))
        path = self.private / "pages" / f"{dataset}-{'discussion' if step == 'final' else reviewer}.html"
        write(path, html)
        return path

    # --- results --------------------------------------------------------------------------------------------------

    def agreement(self, dataset: str) -> dict:
        """First answers only, so discussion cannot raise the figure."""
        state = self.state(dataset)
        self._ready_to_discuss(state, False)
        one, two = (state["first"][r] for r in sorted(state["first"]))
        return kappa([(one[i]["decision"], two[i]["decision"]) for i in state["items"]])

    def report(self, dataset: str) -> Path:
        """Every item the two first answers do not settle. It never suggests which answer is right."""
        state = self.state(dataset)
        self._ready_to_discuss(state, False)
        found = {i: c for i in state["items"] if (c := concerns(dataset, {r: a[i] for r, a in state["first"].items()}))}
        kinds = Counter(k for c in found.values() for k in {text.split(":")[0] for text in c})
        lines = [f"# Disagreement report: {dataset}", "", f"{len(found)} of {len(state['items'])} items need discussion. {sum(state['status'][i] == 'disputed' for i in found)} are still pending.",
                 "", f"Before discussion: {json.dumps(self.agreement(dataset))}", "", *(f"- {k}: {n}" for k, n in sorted(kinds.items()))]
        for i, why in found.items():
            item = state["items"][i]
            lines += ["", f"## {i} ({'pending' if state['status'][i] == 'disputed' else 'settled'})", "", item["claim"], "", *(f"- {w}" for w in why)]
            if "passage" in item:
                lines += ["", "> " + " ".join(item["passage"].split()), "", f"Source: {item['url']}"]
            for r in sorted(state["first"]):
                a = state["first"][r][i]
                lines += ["", f"**{r}: {a['decision']}, {a['certainty']}.** {a['notes']}".rstrip(), *([f"- Deciding words: {a['key_words']}"] if a["key_words"] else []),
                          *(f"- {s['stance']}, {s['type']}, {s['published']}: \"{s['quote']}\" {s['url']} {s['reliability']}".rstrip() for s in a["sources"])]
        path = self.private / "reports" / f"{dataset}-disagreements.md"
        write(path, "\n".join(lines) + "\n")
        return path

    def release(self, dataset: str, version: str, one_person: bool = False) -> Path:
        if dataset == "practice" or not re.fullmatch(r"\d+\.\d+\.\d+", version):
            raise Refused("release claims or passages, with a version such as 1.0.0")
        folder = self.releases / f"{dataset}-v{version}"
        if folder.exists():
            raise Refused(f"{folder.name} already exists and is never changed. Choose a new version")
        state, log = self.state(dataset), self.log(dataset)
        self._ready_to_discuss(state, one_person)
        allowed = ("approved", "excluded") + ("one_review",) * one_person
        if blocked := {k: n for k, n in Counter(state["status"].values()).items() if k not in allowed}:
            raise Refused(f"not finished: {blocked}")
        if any(e["rules_sha256"] != self.rules for e in log):
            raise Refused("some answers used other rules")
        labels, excluded = [], []
        for i, item in state["items"].items():
            entries = [state["final"][i]] if i in state["final"] else [state["first"][r][i] for r in sorted(state["first"])]
            row = {"id": i, "sha256": digest(item), **({"claim": item["claim"]} if dataset == "claims" else {})}
            if state["status"][i] == "excluded":
                excluded.append({**row, "reason": entries[0]["notes"]})
            elif entries[0]["decision"] == "cannot_decide":
                raise Refused(f"{i} is 'cannot decide'. Settle or exclude it on the discussion page")
            else:
                # Passage text belongs to its publisher, so passages are released without it.
                sources = [{**s, "reviewer": e["reviewer"]} for e in entries for s in e["sources"]]
                labels.append({**row, "label": entries[0]["decision"], "certainty": "unsure" if any(e["certainty"] == "unsure" for e in entries) else "sure",
                               "settled_in_discussion": i in state["final"], **({"sources": sources} if dataset == "claims" else {})})
        body = json.dumps({"labels": labels, "excluded": excluded}, indent=2, ensure_ascii=False) + "\n"
        manifest = {
            "dataset": dataset, "version": version, "review_level": "checked by one person, not validated" if one_person else "checked by two people",
            "reviewers": {r: {"had_seen_ai_labels": any(e["seen_ai_labels"] for e in log if e["reviewer"] == r)} for r in sorted(state["first"])},
            "counts": dict(sorted(Counter(r["label"] for r in labels).items())), "excluded": len(excluded),
            "agreement_before_discussion": None if one_person else self.agreement(dataset),
            "labels_sha256": hashlib.sha256(body.encode()).hexdigest(), "rules_sha256": self.rules,
            "log_entries": len(log), "log_last_sha256": log[-1]["sha256"], "source_file_sha256": SOURCES[dataset][1],
            "use": "Development set. These claims were already used to study the app's errors, so they are not an independent test.",
        }
        self.releases.mkdir(parents=True, exist_ok=True)
        part = Path(tempfile.mkdtemp(dir=self.releases))
        try:
            write(part / "labels.json", body)
            write(part / "manifest.json", json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")
            os.replace(part, folder)
        except BaseException:
            shutil.rmtree(part, ignore_errors=True)
            raise
        return folder

    def verify(self) -> list[str]:
        """Check every log, source file and release. Raises Refused at the first problem."""
        out = []
        for dataset in DECISIONS:
            self.items(dataset)
            out.append(f"{dataset}: {len(self.log(dataset))} log entries, source file unchanged")
        if shared := shared_text(list(self.items("practice").values()), [i["claim"] for i in self.items("claims").values()], _passage_rows(PASSAGES_DB)):
            raise Refused(f"practice repeats text from the real review: {', '.join(shared)}")
        out.append("practice: shares no text with the real claims or passages")
        for folder in sorted(self.releases.glob("*-v*")) if self.releases.exists() else []:
            manifest, _ = read_release(folder)
            log, n = self.log(manifest["dataset"]), manifest["log_entries"]
            if len(log) < n or log[n - 1]["sha256"] != manifest["log_last_sha256"]:
                raise Refused(f"{folder.name} does not match the log")
            out.append(f"{folder.name}: unchanged")
        return out


def concerns(dataset: str, answers: dict[str, dict]) -> list[str]:
    """Why these first answers need discussion, even when the labels are the same."""
    out = []
    if len({a["decision"] for a in answers.values()}) > 1:
        out.append("different labels: " + ", ".join(f"{r} {a['decision']}" for r, a in sorted(answers.items())))
    types = {}
    for r, a in sorted(answers.items()):
        quoted = [s for s in a["sources"] if s["stance"] != "looked"]
        if a["certainty"] == "unsure" or a["decision"] == "cannot_decide":
            out.append(f"uncertain: {r}")
        if "outside_knowledge" in a["flags"] or dataset == "claims" and not quoted and a["decision"] not in ("inconclusive", "not_verifiable"):
            out.append(f"missing evidence: {r}")
        if quoted and not any(s["type"] in QUALIFYING for s in quoted):
            out.append(f"source quality: {r} quotes only weaker kinds of source")
        for s in a["sources"]:
            types.setdefault(s["url"], set()).add(s["type"])
    out += [f"source quality: {url} is called {' and '.join(sorted(t))}" for url, t in types.items() if len(t) > 1]
    return out


def read_release(folder: Path) -> tuple[dict, dict]:
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    if text_hash(folder / "labels.json") != manifest["labels_sha256"]:
        raise Refused(f"{folder.name} was changed after it was released")
    return manifest, json.loads((folder / "labels.json").read_text(encoding="utf-8"))


def _real_date(text: str) -> bool:
    if not re.fullmatch(r"\d{4}(-\d\d){0,2}", text):
        return False
    try:
        return date.fromisoformat((text + "-01-01")[:10]) <= date.today()
    except ValueError:
        return False


def kappa(pairs: list[tuple[str, str]]) -> dict:
    n = len(pairs)
    same = sum(a == b for a, b in pairs) / n
    one, two = Counter(a for a, _ in pairs), Counter(b for _, b in pairs)
    chance = sum(one[k] * two[k] for k in one) / n**2
    # Kappa has no value when both people gave one and the same answer throughout.
    return {"items": n, "agreement": round(same, 4), "kappa": None if chance == 1 else round((same - chance) / (1 - chance), 4)}


def self_test():
    claims = [{"id": f"claim-{n:03}", "claim": f"Claim {n}"} for n in range(1, 4)]
    passages = [{"id": f"passage-{n}", "claim": "C", "passage": f"The tower\nopened in 188{n}. </script>", "rating": None, "title": "T", "url": "https://x.org",
                 "publisher": "P", "published": None, "date_kind": None} for n in range(1, 4)]
    source = {"stance": "for", "url": "https://x.org/a", "type": "reference", "published": "2020-01", "read_on": "2026-01-02", "quote": "words", "reliability": ""}

    def answer(item, decision, **changes):
        return {"item_id": item["id"], "item_sha256": digest(item), "decided_at": "2026-12-29T10:00:00.000Z", "decision": decision, "certainty": "sure",
                "notes": "", "sources": [], "key_words": "", "flags": [], **changes}

    def refused(why, action, *args, **kwargs):
        try:
            action(*args, **kwargs)
        except Refused as exc:
            assert why in str(exc), f"expected {why!r}, got {exc}"
        else:
            raise AssertionError(f"accepted: {why}")

    with tempfile.TemporaryDirectory() as tmp:
        def fresh(name):
            root = Path(tmp) / name
            r = Review(root / "private", root / "public", root / "releases", {"claims": claims, "passages": passages, "practice": passages})
            for code, seen in (("R1", True), ("R2", False), ("R3", False)):
                r.add_person(code, f"Name {code}", seen, r.rules[:12], None if seen else ["no"] * 4)
            return r

        def practise(r, *who):
            for code in who:
                r.take(sheet(code, [answer(i, "unrelated") for i in passages], "practice"))

        r = fresh("a")
        refused("already registered", r.add_person, "R4", "name r1", True, r.rules)
        refused("current rules", r.add_person, "R4", "New", True, "0" * 12)
        refused("current rules", r.add_person, "R4", "New", True, "")
        for given in (None, ["no"] * 3, ["no", "no", "no", "not sure"], ["no", "yes", "no", "no"]):
            refused("all four", r.add_person, "R4", "New", False, r.rules, given)
        refused("practice first", r.build, "claims", "R1")

        def sheet(who, answers, dataset="claims", step="independent", **changes):
            return {"dataset": dataset, "reviewer": who, "step": step, "rules_sha256": r.rules, "attested": True, "participants": ["R1", "R2"], "answers": answers, **changes}

        yes = lambda c, **k: answer(c, "supported", sources=[source], **k)  # noqa: E731
        no = lambda c, **k: answer(c, "contradicted", sources=[{**source, "stance": "against"}], **k)  # noqa: E731
        for why, a in (
            ("needs a source for", answer(claims[0], "supported")), ("needs a source against", answer(claims[0], "contradicted", sources=[source])),
            ("needs a source against", answer(claims[0], "mixed", sources=[source], notes="n")), ("note is required", answer(claims[0], "cannot_decide")),
            ("note is required", answer(claims[0], "not_verifiable", certainty="unsure")), ("where you looked", answer(claims[0], "inconclusive")), ("explain why", answer(claims[0], "not_verifiable", notes=" ")),
            ("exact words", answer(claims[0], "supported", sources=[{**source, "quote": " "}])), ("web address", answer(claims[0], "supported", sources=[{**source, "url": "javascript:x"}])),
            ("publication date", answer(claims[0], "supported", sources=[{**source, "published": "2020-13"}])), ("date you read it", answer(claims[0], "supported", sources=[{**source, "read_on": "2026"}])),
            ("not allowed", answer(claims[0], "maybe")), ("not allowed", answer(claims[0], "exclude", notes="n")), ("changed item", {**yes(claims[0]), "item_sha256": "0"}),
            ("damaged", {**yes(claims[0]), "sources": [{}]}), ("damaged", {**yes(claims[0]), "notes": None}),
        ):
            refused(why, r.take, sheet("R1", [a]))
        refused("confirm", r.take, sheet("R1", [yes(claims[0])], attested=False))
        refused("unknown reviewer", r.take, sheet("R9", [yes(claims[0])]))
        refused("rules have changed", r.take, sheet("R1", [yes(claims[0])], rules_sha256="old"))
        refused("not an answer file", r.take, {"x": 1})
        refused("repeated", r.take, sheet("R1", [yes(claims[0]), yes(claims[0])]))
        refused("claim-002", r.take, sheet("R1", [yes(claims[0]), answer(claims[1], "supported")]))
        assert r.check("claims", claims[0], answer(claims[0], "not_verifiable", notes="a matter of taste"), False) == []
        assert r.log("claims") == []  # one bad answer keeps the whole file out

        assert r.take(sheet("R1", [yes(claims[0]), yes(claims[1])])) == 2
        assert r.take(sheet("R1", [yes(claims[0]), yes(claims[1])])) == 0  # importing twice adds nothing
        refused("changed answer needs", r.take, sheet("R1", [no(claims[1])]))
        assert r.take(sheet("R1", [no(claims[1], notes="misread it")])) == 1 and r.log("claims")[-1]["replaces"] == 2
        assert Counter(r.state("claims")["status"].values()) == {"one_review": 2, "pending": 1}
        refused("must finish", r.build, "claims", "R1", "final")
        refused("must finish", r.take, sheet("R1", [yes(claims[0], notes="n")], step="final"))
        r.take(sheet("R1", [answer(claims[2], "cannot_decide", notes="too vague")]))
        r.take(sheet("R2", [yes(claims[0]), yes(claims[1])]))
        refused("third person", r.take, sheet("R3", [yes(claims[0])]))
        refused("must finish", r.agreement, "claims")
        r.take(sheet("R2", [answer(claims[2], "cannot_decide", notes="vague")]))
        refused("closed", r.take, sheet("R2", [no(claims[0], notes="late")]))
        assert list(r.state("claims")["status"].values()) == ["approved", "disputed", "disputed"]
        assert r.agreement("claims") == {"items": 3, "agreement": 0.6667, "kappa": 0.5}  # chance (1*2 + 1*0 + 1*1)/9 = 1/3
        refused("not finished", r.release, "claims", "1.0.0")
        refused("people who took part", r.take, sheet("R1", [no(claims[1], notes="n")], step="final", participants=["R1"]))
        refused("already agree", r.take, sheet("R1", [no(claims[0], notes="n")], step="final"))
        refused("note is required", r.take, sheet("R1", [no(claims[1])], step="final"))
        discussion = r.build("claims", "R1", "final").read_text(encoding="utf-8")
        assert '"answers"' in discussion and "Claim 1\"" not in discussion and "Claim 2" in discussion
        r.take(sheet("R1", [no(claims[1], notes="agreed"), answer(claims[2], "exclude", notes="no date")], step="final"))
        registered = r.private / "reviewers.json"
        registered.write_text(registered.read_text(encoding="utf-8").replace("true", "false"), encoding="utf-8")
        folder = r.release("claims", "1.0.0")  # still shows that R1 had seen the labels: the log says so
        manifest, labels = read_release(folder)
        assert manifest["counts"] == {"contradicted": 1, "supported": 1} and manifest["excluded"] == 1 and manifest["agreement_before_discussion"]["agreement"] == 0.6667
        assert manifest["reviewers"] == {"R1": {"had_seen_ai_labels": True}, "R2": {"had_seen_ai_labels": False}} and "Name R1" not in json.dumps([manifest, labels])
        refused("already exists", r.release, "claims", "1.0.0")
        again = Review(r.private, r.public, Path(tmp) / "again", r._items).release("claims", "1.0.0")
        assert all((folder / f).read_bytes() == (again / f).read_bytes() for f in ("labels.json", "manifest.json"))
        assert "claims-v1.0.0: unchanged" in r.verify()
        r.take(sheet("R1", [yes(claims[1], notes="new source found")], step="final"))
        assert "claims-v1.0.0: unchanged" in r.verify()  # a later answer does not disturb an old version

        path = r.log_path("claims")
        good = path.read_text(encoding="utf-8")
        lines = good.splitlines(keepends=True)
        for bad in (good.replace("misread it", "misread"), "".join(lines[1:]), "".join([lines[1], lines[0], *lines[2:]]), "".join(lines[:2] + lines[3:]), good + "{\n"):
            write(path, bad)
            refused("claims.log.jsonl", r.log, "claims")
        write(path, "".join(lines[:3]))  # a cut end keeps a valid chain; the release still shows it
        refused("does not match the log", r.verify)
        write(path, good)
        changed = Review(r.private, r.public, r.releases, {**r._items, "claims": [{**claims[0], "claim": "Reworded"}, *claims[1:]]})
        assert changed.state("claims")["status"]["claim-001"] == "pending"
        write(folder / "labels.json", "{}")
        refused("changed after", r.verify)

        real_replace = os.replace
        try:
            os.replace = lambda *a: (_ for _ in ()).throw(OSError("disk full"))
            try:
                r.take(sheet("R1", [no(claims[1], notes="again")], step="final"))
            except OSError:
                pass
            else:
                raise AssertionError("write did not fail")
        finally:
            os.replace = real_replace
        assert path.read_text(encoding="utf-8") == good

        q = fresh("c")
        practise(q, "R1")
        refused("both reviewers must finish the practice", q.build, "claims", "R1")
        assert q.build("claims", "R1", one_person=True)
        practise(q, "R2")
        assert q.log("claims") == q.log("passages") == [] and len(q.log("practice")) == 6
        refused("release claims or passages", q.release, "practice", "1.0.0")
        weak = {**source, "type": "user_generated"}
        q.take(sheet("R1", [yes(claims[0]), yes(claims[1], certainty="unsure", notes="old page"), yes(claims[2])]))
        refused("must finish", q.report, "claims")
        assert "old page" not in q.build("claims", "R2").read_text(encoding="utf-8")  # the second person never sees the first answers
        q.take(sheet("R2", [answer(claims[0], "supported", sources=[weak]), yes(claims[1]), yes(claims[2])]))
        assert list(q.state("claims")["status"].values()) == ["disputed", "disputed", "approved"]  # the same label alone is not enough
        report = q.report("claims").read_text(encoding="utf-8")
        assert "2 of 3 items need discussion. 2 are still pending" in report and "- source quality: 1" in report and "- uncertain: R1" in report and "claim-003" not in report
        refused("not finished", q.release, "claims", "1.0.0")
        q.take(sheet("R1", [yes(claims[0], notes="same finding"), yes(claims[1], notes="page is current")], step="final"))
        assert read_release(q.release("claims", "1.0.0"))[0]["counts"] == {"supported": 3} and q.log("claims")[0]["item"] == claims[0]
        flagged = answer(passages[0], "unrelated", flags=["outside_knowledge"])
        assert concerns("passages", {"R1": flagged, "R2": flagged}) == ["missing evidence: R1", "missing evidence: R2"]

        p = fresh("b")
        ok = lambda i, d="direct_support", **k: answer(i, d, **{"key_words": "tower opened", **k})  # noqa: E731
        refused("select the words", p.take, sheet("R1", [ok(passages[0], key_words="")], "passages"))
        refused("not in the passage", p.take, sheet("R1", [ok(passages[0], key_words="tower closed")], "passages"))
        refused("unknown tick box", p.take, sheet("R1", [ok(passages[0], flags=["x"])], "passages"))
        assert p.take(sheet("R1", [ok(i, d) for i, d in zip(passages, ("indirect_support", "unrelated", "insufficient"))], "passages")) == 3
        assert p.log_path("passages").is_relative_to(p.private)
        refused("both reviewers", p.release, "passages", "1.0.0")
        manifest, labels = read_release(p.release("passages", "1.0.0", one_person=True))
        assert manifest["review_level"] == "checked by one person, not validated" and "tower" not in json.dumps(labels)
        practise(p, "R1", "R2")
        page = p.build("passages", "R1").read_text(encoding="utf-8")
        assert page.count("</script>") == TEMPLATE.read_text(encoding="utf-8").count("</script>")

        rows = [{"id": f"{n:03}", "claim": f"C{n % 5}", "passage": "p", "rating": None, "title": "t", "url": "u", "publisher": "p", "published": None, "date_kind": None,
                 "relation": ("supports", "context", "contradicts", "unrelated")[n % 4], "tier": "official" if n % 3 else "unknown"} for n in range(600)]
        groups = passage_groups(rows)
        assert (len(groups["used"]), len(groups["neutral"]), len(groups["sampled"])) == (200, 200, 100)
        assert groups == passage_groups(rows)
        mine = [{"id": "x", "claim": "One two three four five six.", "passage": "Short"}]
        assert shared_text(mine, ["Zero one, TWO three four five"], []) == ["x"] and shared_text(mine, ["one two three four", "short story"], []) == []
        assert shared_text(mine, ["Short"], []) == ["x"]
        assert set(passage_items(rows)[0]) == {"id", "claim", "passage", "rating", "title", "url", "publisher", "published", "date_kind"}
        assert kappa([("a", "a")] * 3)["kappa"] is None and kappa([("a", "b"), ("b", "a")])["kappa"] == -1
    print("self-test passed")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--self-test", action="store_true")
    commands = parser.add_subparsers(dest="command")
    add = commands.add_parser("reviewer", help="register a person under a code")
    add.add_argument("code")
    add.add_argument("--name", required=True)
    add.add_argument("--seen-ai-labels", choices=("yes", "no"), required=True)
    add.add_argument("--agreed-rules", required=True, help="the fingerprint the person confirmed in the agreement")
    add.add_argument("--exposure", nargs=4, choices=("yes", "no", "unsure"), help="the person's four answers, in order. Needed for --seen-ai-labels no")
    page = commands.add_parser("build", help="make a review page")
    page.add_argument("dataset", choices=DECISIONS)
    page.add_argument("reviewer")
    commands.add_parser("import", help="add a downloaded answer file to the log").add_argument("file", type=Path)
    talk = commands.add_parser("discuss", help="make a page of the differences")
    talk.add_argument("dataset", choices=DECISIONS)
    talk.add_argument("--reviewer", default="R1", help="who writes the answers down")
    commands.add_parser("agreement").add_argument("dataset", choices=DECISIONS)
    commands.add_parser("report", help="write the disagreement report").add_argument("dataset", choices=DECISIONS)
    out = commands.add_parser("release", help="freeze a version")
    out.add_argument("dataset", choices=("claims", "passages"))
    out.add_argument("version")
    for command in (page, commands.choices["import"], talk, out):
        command.add_argument("--one-person", action="store_true", help="only when no second reviewer can be found")
    commands.add_parser("status")
    commands.add_parser("verify")
    a = parser.parse_args()
    if a.self_test:
        return self_test()
    r = Review()
    try:
        if a.command == "reviewer":
            r.add_person(a.code, a.name, a.seen_ai_labels == "yes", a.agreed_rules, a.exposure)
            print(f"Registered {a.code}, {'NOT blind: has seen AI labels' if a.seen_ai_labels == 'yes' else 'blind: has not seen AI labels'}. The name stays on this computer.")
        elif a.command == "build":
            print(f"Open this page in a browser: {r.build(a.dataset, a.reviewer, one_person=a.one_person)}")
        elif a.command == "import":
            try:
                data = json.loads(a.file.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                raise Refused(f"cannot read {a.file}: {exc}") from exc
            print(f"{r.take(data, a.one_person)} new answers recorded.")
        elif a.command == "discuss":
            print(f"Open this page together: {r.build(a.dataset, a.reviewer, 'final', a.one_person)}")
        elif a.command == "agreement":
            print(json.dumps(r.agreement(a.dataset), indent=2))
        elif a.command == "report":
            print(f"Written {r.report(a.dataset)}")
        elif a.command == "release":
            print(f"Released {r.release(a.dataset, a.version, a.one_person)}")
        elif a.command == "verify":
            print("\n".join(r.verify()))
        elif a.command == "status":
            print(f"rules fingerprint: {r.rules[:12]}")
            for dataset in DECISIONS:
                s = r.state(dataset)
                print(f"{dataset}: {len(s['items'])} items, {dict(Counter(s['status'].values()))}", *(f"{k} {len(v)} answered" for k, v in s["first"].items()), sep=", ")
        else:
            parser.print_help()
    except Refused as exc:
        raise SystemExit(f"Refused: {exc}")


if __name__ == "__main__":
    main()
