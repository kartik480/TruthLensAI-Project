"""The benchmark tool, on invented records in temporary folders. No figure here says anything about the app."""

import csv
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "research" / "benchmark"))
import evaluate as bench  # noqa: E402

CARD = {
    "name": "invented", "version": "1.0.0", "kind": "claims", "purpose": "synthetic", "source": "invented for a test", "licence": "none", "collected_how": "written by the test",
    "labels_made_by": "people", "labellers_saw_app_answers": "no", "labellers_saw_public_labels": "no", "prepared_by": "test",
}
ANSWERS = {"made_at": "2026-12-30", "code_commit": "0" * 40, "models": {"none": "invented"}, "config": {"rules": "invented"}}
PEOPLE = {"labeller_1": "L1", "labeller_2": "L2", "settled_by": "", "label_basis": "invented"}


@pytest.fixture(autouse=True)
def own_registers(tmp_path, monkeypatch):
    """The real registers are never written. Development data is left out here, because a fresh clone does not have all of it."""
    home = tmp_path / "bench"
    (home / "registrations").mkdir(parents=True)
    (home / "results").mkdir()
    for name in ("test_use_log.csv", "dataset_versions.csv"):
        header = (bench.BENCH / name).read_text(encoding="utf-8").splitlines()[0]
        (home / name).write_text(header + "\n", encoding="utf-8")
    (home / "used_data.json").write_text("[]", encoding="utf-8")
    (home / "used_media.csv").write_text("name,sha256,picture_hash\n", encoding="utf-8")
    monkeypatch.setattr(bench, "BENCH", home)
    return home


def write(path, rows):
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, list(dict.fromkeys(k for r in rows for k in r)))
        writer.writeheader()
        writer.writerows(rows)


def labelled(label, **more):
    return {**PEOPLE, "label": label, "label_1": label, "label_2": label, "split": "validation", **more}


def claim(n, label="supported", **more):
    # Words that no other record shares, so that nothing looks copied
    return labelled(label, id=f"c{n}", claim=f"zor{n} vel{n} mip{n} tak{n}", group=f"g{n}", topic="invented", **more)


def passage(n, label, **more):
    return labelled(label, id=f"p{n}", **{"claim_id": f"c{n}", "claim": f"zor{n} vel{n}", "passage": " ".join(f"w{n}x{i}" for i in range(9)), "source_url": f"https://example.org/{n}",
                                          "group": f"g{n}", "mismatch": "none", "origin": f"o{n}", **more})


def dataset(folder, rows, where="set", **card):
    path = folder / where
    path.mkdir()
    (path / "dataset.json").write_text(json.dumps(CARD | card), encoding="utf-8")
    write(path / "records.csv", rows)
    return path


def answered(folder, rows, **card):
    path = folder / "answers.csv"
    write(path, rows)
    path.with_suffix(".json").write_text(json.dumps(ANSWERS | card), encoding="utf-8")
    return path


def scored(tmp_path, folder, rows, out="result.json", **kw):
    return bench.score(folder, "validation", answered(tmp_path, rows), tmp_path / out, **{"rounds": 200, **kw})


def problems(folder):
    return "\n".join(bench.audit(folder)["problems"])


# --- figures ----------------------------------------------------------------------------------------------------------


def test_claim_figures(tmp_path):
    #         label          answer          count
    pairs = [("supported", "supported")] * 6 + [("supported", "inconclusive")] * 2 + [("contradicted", "contradicted")] * 3 + [("contradicted", "supported")] * 1
    rows = [claim(n, label) for n, (label, _) in enumerate(pairs)]
    r = scored(tmp_path, dataset(tmp_path, rows), [{"id": f"c{n}", "prediction": said} for n, (_, said) in enumerate(pairs)])
    o = r["figures"]["outcomes"]
    assert (o["accuracy"]["count"], o["accuracy"]["of"], o["accuracy"]["value"]) == (9, 12, 0.75)
    assert o["confusion"]["supported"] == {"supported": 6, "contradicted": 0, "mixed": 0, "inconclusive": 2, "not_verifiable": 0}
    s = o["by_label"]["supported"]
    assert (s["precision"]["value"], s["recall"]["value"], s["f1"]["value"]) == (round(6 / 7, 4), 0.75, 0.8)
    assert (s["false_supported"]["count"], s["false_supported"]["of"]) == (1, 4)
    assert o["by_label"]["contradicted"]["f1"]["value"] == round(6 / 7, 4)
    assert o["by_label"]["mixed"]["recall"]["value"] is None  # no such label: no figure, not zero
    assert o["macro_f1"]["value"] == round((0.8 + 6 / 7) / 2, 4)
    assert r["figures"]["checkable_claims"] == {
        "coverage": {"value": round(10 / 12, 4), "count": 10, "of": 12, "groups": 12, "range_95": bench.media_eval.wilson(10, 12), "few": True},
        "accuracy_when_decided": {"value": 0.9, "count": 9, "of": 10, "groups": 10, "range_95": bench.media_eval.wilson(9, 10), "few": True}}
    assert r["agreement_between_people"]["kappa"] == 1


def test_wilson_matches_scipy():
    from scipy.stats import binomtest

    for hits, n in ((0, 10), (7, 10), (45, 50), (30, 30)):
        exact = binomtest(hits, n).proportion_ci(method="wilson")
        assert bench.media_eval.wilson(hits, n) == pytest.approx([exact.low, exact.high], abs=1e-4)


def test_related_records_widen_the_range():
    alone = [{"family": n, "ok": n < 30} for n in range(40)]
    related = [{"family": n // 4, "ok": n < 30} for n in range(40)]
    a, b = (bench.share(rows, lambda r: r["ok"]) for rows in (alone, related))
    assert a["value"] == b["value"] == 0.75 and (a["groups"], b["groups"]) == (40, 10)
    assert b["range_95"][1] - b["range_95"][0] > 1.5 * (a["range_95"][1] - a["range_95"][0])


def test_resampled_ranges():
    rows = [{"family": n, "truth": "a", "said": "a" if n % 4 else "b"} for n in range(40)]
    one, again = (bench.resampled(rows, lambda some: bench.f1s(some, ("a", "b")), seed, 300)["f1 a"] for seed in (1, 1))
    assert one == again
    assert one["range_95"][0] < one["value"] < one["range_95"][1]
    assert bench.resampled(rows[:9], lambda some: bench.f1s(some, ("a", "b")), 1, 300)["f1 a"]["range_95"] is None  # too few groups
    assert bench.resampled([{**r, "said": "a"} for r in rows], lambda some: bench.f1s(some, ("a", "b")), 1, 300)["f1 a"]["range_95"] is None  # no variation


def test_passage_figures(tmp_path):
    same = " ".join(f"copied{i}" for i in range(9))
    rows = [
        passage(1, "direct_support"), passage(2, "direct_contradiction"), passage(3, "indirect_support"), passage(4, "insufficient"),
        passage(5, "unrelated", mismatch="subject"), passage(6, "unrelated", mismatch="event"),
        passage(7, "direct_support", passage=same, origin="o"), passage(8, "direct_support", passage=same, origin="o", claim_id="c7", group="g7"), passage(9, "direct_support", claim_id="c7", group="g7"),
    ]
    said = ["supports", "supports", "context", "unrelated", "supports", "unrelated", "supports", "supports", "contradicts"]
    joined = ["1", "1", "1", "1", "1", "1", "a", "a", "a"]
    r = scored(tmp_path, dataset(tmp_path, rows, kind="passages"), [{"id": x["id"], "prediction": s, "independence_group": j} for x, s, j in zip(rows, said, joined)])
    f, strict, wide = r["figures"], r["figures"]["only_direct_counts_as_evidence"], r["figures"]["indirect_counts_as_evidence"]
    count = lambda x: (x["count"], x["of"])  # noqa: E731
    assert count(strict["relevance_precision"]) == (5, 6) and count(strict["relevance_recall"]) == (5, 5) and count(strict["kept_out_when_not_evidence"]) == (3, 4)
    assert count(wide["relevance_recall"]) == (5, 6)
    assert strict["sides"]["confusion"]["contradiction"] == {"support": 1, "contradiction": 0, "not evidence": 0}
    assert strict["sides"]["confusion"]["support"] == {"support": 3, "contradiction": 1, "not evidence": 0}
    assert count(f["counted_by_directness"]["direct"]) == (5, 5) and count(f["counted_by_directness"]["indirect"]) == (0, 1)
    assert count(f["counted_despite_mismatch"]["subject"]) == (1, 1) and count(f["counted_despite_mismatch"]["event"]) == (0, 1)
    assert count(f["copies_of_one_report"]["found"]) == (1, 1) and count(f["copies_of_one_report"]["joined_rightly"]) == (1, 3)
    assert r["notes"] == ["p7 and p8 have the same text"]


def picture(path, seed):
    Image.fromarray(np.random.default_rng(seed).integers(0, 255, (8, 8, 3), np.uint8)).resize((256, 256)).save(path)


def medium(n, kind, group=None, split="validation"):
    return dict(zip(bench.media_eval.COLUMNS, (f"m{n}", f"m{n}.png", kind, split, "genuine", "invented", "invented", "", "none", "", group or f"f{n}", "clean", "")))


def fusion_set(tmp_path, cases, media):
    folder = dataset(tmp_path, cases, kind="fusion")
    for m in media:
        if m["media_type"] == "image":
            picture(folder / m["path"], int(m["id"][1:]))
        else:
            (folder / m["path"]).write_bytes(m["id"].encode())
    write(folder / "media.csv", media)
    return folder


def case(n, label, types, ids, **more):
    return labelled(label, id=f"k{n}", claim=f"zor{n} vel{n} mip{n}", media_types=types, media_ids=ids, group=f"g{n}", **more)


def test_fusion_figures(tmp_path, monkeypatch):
    # Reading a video needs a real file; the video and sound here are only names
    real = bench.media_eval.fingerprints
    monkeypatch.setattr(bench.media_eval, "fingerprints", lambda path, kind: real(path, kind if kind == "image" else "audio"))
    cases = [case(1, "claim_contradicted", "image", "m1"), case(2, "media_likely_synthetic", "audio", "m2"), case(3, "supported_no_concerns", "video", "m3"),
             case(4, "conflicting_evidence", "image;audio", "m4;m5"), case(5, "insufficient_evidence", "", "")]
    folder = fusion_set(tmp_path, cases, [medium(1, "image"), medium(2, "audio"), medium(3, "video"), medium(4, "image"), medium(5, "audio")])
    row = lambda n, said, level, outcome, verdict="likely_not_ai", variant="complete": {  # noqa: E731
        "id": f"k{n}", "variant": variant, "prediction": said, "support_level": level, "claim_outcome": outcome, "media_verdict": verdict, "match": "related"}
    r = scored(tmp_path, folder, [
        row(1, "claim_contradicted", "moderate", "contradicted"), row(2, "media_likely_synthetic", "weak", "supported", "likely_synthetic"), row(3, "claim_contradicted", "strong", "contradicted"),
        row(4, "conflicting_evidence", "weak", "mixed"), row(5, "insufficient_evidence", "none", "inconclusive", ""),
        row(1, "insufficient_evidence", "none", "inconclusive", variant="without_claim"), row(4, "claim_contradicted", "strong", "contradicted", variant="without_audio")])
    f = r["figures"]
    count = lambda x: (x["count"], x["of"])  # noqa: E731
    assert {k: count(v) for k, v in f["by_parts_present"].items()} == {
        "image and claim": (1, 1), "audio and claim": (1, 1), "video and claim": (0, 1), "several media and claim": (1, 1), "no media and claim": (1, 1)}
    assert count(f["assessments"]["accuracy"]) == (4, 5)
    assert count(f["warning_or_not"]["fusion"]["found"]) == (3, 3) and count(f["warning_or_not"]["fusion"]["false_warning"]) == (1, 2)
    assert count(f["warning_or_not"]["claim_part"]["found"]) == (2, 3)
    assert f["fusion_against"]["claim_part"] == {"only_fusion_right": 1, "only_claim_part_right": 0, "mcnemar_p": 1.0}
    assert count(f["part_removed"]["without_claim"]["more_certain_with_less_evidence"]) == (0, 1)
    assert count(f["part_removed"]["without_audio"]["more_certain_with_less_evidence"]) == (1, 1)
    assert count(f["uncertainty"]["coverage"]) == (4, 5) and count(f["uncertainty"]["accuracy_when_decided"]) == (3, 4)
    assert count(f["uncertainty"]["accuracy_by_support_level"]["strong"]) == (0, 1)


def test_media_figures_reuse_media_eval(tmp_path):
    rows = [{**medium(n, "image"), "label": "synthetic" if n < 6 else "genuine", "method": "invented" if n < 6 else ""} for n in range(12)]
    folder = dataset(tmp_path, rows, kind="media", labels_made_by="record")
    for n in range(12):
        picture(folder / f"m{n}.png", n)
    r = scored(tmp_path, folder, [{"id": f"m{n}", "verdict": "likely_ai" if n < 5 or n == 11 else "likely_not_ai", "score": 0.9 if n < 5 or n == 11 else 0.1} for n in range(12)])
    f = r["figures"]["image"]
    assert (f["recall"]["count"], f["recall"]["of"], f["false_positive_rate"]["count"]) == (5, 6, 1)
    assert f["precision_in_this_set"]["value"] == round(5 / 6, 4) and f["roc_auc"]["range_95"]


# --- records that are not in order ------------------------------------------------------------------------------------


def test_nothing_is_dropped_in_silence(tmp_path):
    rows = [claim(n) for n in range(5)] + [claim(5, "cannot_decide")]
    r = scored(tmp_path, dataset(tmp_path, rows), [
        {"id": "c0", "prediction": "supported", "research_complete": "yes"}, {"id": "c1", "prediction": "perhaps", "research_complete": "yes"}, {"id": "c2", "prediction": "supported", "research_complete": "no"},
        {"id": "c4", "prediction": "supported", "research_complete": "yes"}, {"id": "c5", "prediction": "supported", "research_complete": "yes"}])
    assert {e["id"]: e["reason"] for e in r["excluded"]} == {
        "c5": "people could not decide on a label", "c1": "no valid answer ('perhaps')", "c2": "research did not finish", "c3": "no answer"}
    assert r["counts"] == {"in_split": 6, "scored": 2, "groups": 2, "without_usable_answer": 3, "undecided_by_people": 1}
    assert r["figures"]["outcomes"]["accuracy"]["value"] == 1 and r["figures"]["outcomes"]["accuracy_if_unanswered_is_wrong"] == 0.4
    assert r["records"] == [{"id": i, "family": i, "label": "supported", "answer": "supported"} for i in ("c0", "c4")]


@pytest.mark.parametrize("change, message", [
    ({"label": ""}, "c1: no label"), ({"label": "true"}, "c1: label is 'true'"), ({"label_2": ""}, "c1: no label_2"), ({"group": ""}, "c1: no group"), ({"label_basis": ""}, "c1: no label_basis"),
    ({"split": "dev"}, "c1: split is 'dev'"), ({"labeller_2": "L1"}, "same person"), ({"label_2": "mixed"}, "settled_by is empty"), ({"label": "mixed"}, "both people chose 'supported'"),
    ({"id": "c0"}, "c0: used for 2 records"), ({"claim": "ZOR0 vel0, mip0 tak0!"}, "c0 and c1 have the same text"), ({"claim": "zor0 vel0 mip0 other"}, "c0 and c1 have almost the same text"),
    ({"group": "g9;g0", "split": "test"}, "related records of c0 are in several splits: test, validation"),
])
def test_faulty_records_stop_the_evaluation(tmp_path, change, message):
    folder = dataset(tmp_path, [claim(0), claim(1) | change])
    assert message in problems(folder)
    with pytest.raises(bench.Refused, match="Nothing was scored"):
        scored(tmp_path, folder, [{"id": "c0", "prediction": "supported"}])
    assert not (tmp_path / "result.json").exists()


def test_similar_claims_that_a_person_checked(tmp_path):
    folder = dataset(tmp_path, [claim(0), claim(1) | {"claim": "zor0 vel0 mip0 other", "similar_checked": "another year"}])
    found = bench.audit(folder)
    assert not found["problems"] and found["notes"] == ["c0 and c1 have almost the same text"] and found["groups"] == 2


def test_empty_and_unreadable_datasets(tmp_path):
    folder = dataset(tmp_path, [claim(0)])
    header = (folder / "records.csv").read_text(encoding="utf-8").splitlines()[0]
    (folder / "records.csv").write_text(header + "\n", encoding="utf-8")
    assert "there are no records" in problems(folder)
    (folder / "records.csv").write_text("id,claim\n1,a\n", encoding="utf-8")
    assert "no column split, group" in problems(folder)
    (folder / "records.csv").write_text("id,claim\n1,a,b\n", encoding="utf-8")
    with pytest.raises(bench.Refused, match="more cells than columns"):
        bench.audit(folder)


def test_label_origin(tmp_path):
    assert "Labels made by an AI" in problems(dataset(tmp_path, [claim(0)], "a", labels_made_by="AI"))
    assert "labellers_saw_app_answers must be 'no'" in problems(dataset(tmp_path, [claim(0)], "b", labellers_saw_app_answers="yes"))
    assert "no licence" in problems(dataset(tmp_path, [claim(0)], "c", licence=""))


def test_answers_must_fit_the_dataset(tmp_path):
    folder = dataset(tmp_path, [claim(0)])
    for rows, message in (([{"id": "x", "prediction": "supported"}], "unknown records: x"), ([{"id": "c0", "prediction": "supported"}] * 2, "several answers for: c0"), ([{"id": "c0"}], "no column prediction")):
        with pytest.raises(bench.Refused, match=message):
            scored(tmp_path, folder, rows)
    with pytest.raises(bench.Refused, match="no models"):
        bench.score(folder, "validation", answered(tmp_path, [{"id": "c0", "prediction": "supported"}], models={}), tmp_path / "r.json")


# --- related records and leakage --------------------------------------------------------------------------------------


def test_related_records_form_one_group(tmp_path):
    rows = [claim(0) | {"group": "a"}, claim(1) | {"group": "a;b"}, claim(2) | {"group": "b"}, claim(3)]
    assert bench.audit(dataset(tmp_path, rows))["families"] == ["c0", "c0", "c0", "c3"]
    rows = [passage(1, "unrelated"), passage(2, "unrelated", claim_id="c1", split="test")]
    assert "related records of p1 are in several splits" in problems(dataset(tmp_path, rows, "passages", kind="passages"))


def test_fusion_cases_with_related_media(tmp_path):
    cases = [case(1, "insufficient_evidence", "image", "m1"), case(2, "insufficient_evidence", "image", "m2"), case(3, "insufficient_evidence", "image", "m3", split="test")]
    folder = fusion_set(tmp_path, cases, [medium(1, "image", "event"), medium(2, "image", "event"), medium(3, "image", split="test")])
    found = bench.audit(folder)
    assert not found["problems"] and found["families"] == ["k1", "k1", "k3"]
    write(folder / "media.csv", [medium(1, "image", "event"), medium(2, "audio"), medium(3, "image", "event", "test")])
    assert all(m in problems(folder) for m in ("group event is in several splits", "k2: media_types does not match", "related records of k1 are in several splits"))
    write(folder / "media.csv", [medium(1, "image")])
    assert "k2: media.csv has no 'm2'" in problems(folder)


def test_used_texts_are_recognised(tmp_path, own_registers):
    old = dataset(tmp_path, [claim(0), claim(1)], "old", purpose="independent")
    bench.register(old, "changed a rule")
    again = problems(dataset(tmp_path, [claim(0), claim(1)], "again", version="2.0.0"))
    assert "this dataset is registered as used: changed a rule" in again and "c0: the same as used data 'invented 1.0.0'" in again
    near = [claim(7) | {"claim": "zor0 vel0 mip0 changed"}]
    assert "c7: very similar to used data" in problems(dataset(tmp_path, near, "near"))
    checked = bench.audit(dataset(tmp_path, [near[0] | {"similar_checked": "another place"}], "checked"))
    assert not checked["problems"] and "c7: very similar" in checked["notes"][0]
    (old / "records.csv").unlink()
    assert "cannot compare with used data" in problems(dataset(tmp_path, [claim(9)], "blind"))


def test_used_media_are_recognised(tmp_path, own_registers):
    folder = dataset(tmp_path, [medium(1, "image")], kind="media", purpose="independent", labels_made_by="record")
    picture(folder / "m1.png", 1)
    bench.register(folder, "chose a cut-off")
    copy = dataset(tmp_path, [medium(2, "image")], "copy", kind="media", labels_made_by="record")
    with Image.open(folder / "m1.png") as image:
        image.resize((200, 200)).save(copy / "m2.png")
    assert "m2: looks like used data 'invented 1.0.0/m1'" in problems(copy)
    (own_registers / "used_media.csv").unlink()
    with pytest.raises(bench.Refused, match="used_media.csv is missing"):
        bench.audit(copy)


def test_development_claims_are_not_a_test_set(tmp_path, monkeypatch):
    """With the real list of used data: the 50 claims must be refused, whatever the new file says."""
    entry = next(e for e in json.loads((ROOT / "research" / "benchmark" / "used_data.json").read_text(encoding="utf-8")) if e["path"] == "research/claim_eval.csv")
    (bench.BENCH / "used_data.json").write_text(json.dumps([entry]), encoding="utf-8")
    texts = [r["claim"] for r in bench.table(ROOT / "research" / "claim_eval.csv")[1]]
    found = bench.audit(dataset(tmp_path, [claim(n) | {"claim": t} for n, t in enumerate(texts)], purpose="independent"))
    assert len(texts) == 50 and sum("used data '50 development claims'" in p for p in found["problems"]) == 50


# --- versions, the test set, results ----------------------------------------------------------------------------------


def test_a_frozen_version_cannot_change(tmp_path):
    folder = dataset(tmp_path, [claim(0), claim(1)], purpose="independent")
    sha = bench.freeze(folder)
    write(folder / "records.csv", [claim(1), claim(0)])  # the order does not matter
    assert bench.freeze(folder) == sha and len(bench.table(bench.BENCH / "dataset_versions.csv")[1]) == 1
    write(folder / "records.csv", [claim(0), claim(1, "mixed")])
    assert "was frozen with other content" in problems(folder)
    with pytest.raises(bench.Refused, match="invented data"):
        bench.freeze(dataset(tmp_path, [claim(0)], "other", name="other"))


def test_opening_the_test_set(tmp_path, own_registers, monkeypatch):
    folder = dataset(tmp_path, [claim(n, split="test") for n in range(3)], purpose="independent")
    rows = answered(tmp_path, [{"id": f"c{n}", "prediction": "supported"} for n in range(3)])
    plan, log = own_registers / "registrations" / "plan.md", own_registers / "test_use_log.csv"
    run = lambda out, **kw: bench.score(folder, "test", rows, tmp_path / out, **{"registration": plan, "opened_by": "L9", "reason": "invented", "rounds": 20, **kw})  # noqa: E731
    with pytest.raises(bench.Refused, match="freeze"):
        run("a.json")
    sha = bench.freeze(folder)
    with pytest.raises(bench.Refused, match="--registration"):
        run("a.json", reason=None)
    plan.write_text("a plan", encoding="utf-8")
    with pytest.raises(bench.Refused, match="commit the registration first"):
        run("a.json")
    monkeypatch.setattr(bench, "git", lambda *a: (True, ""))  # as if it were committed
    with pytest.raises(bench.Refused, match="does not name the SHA-256"):
        run("a.json")
    assert not bench.table(log)[1]
    plan.write_text(f"dataset {sha}", encoding="utf-8")
    assert run("a.json")["earlier_openings_of_this_test_set"] == 0
    assert run("b.json")["earlier_openings_of_this_test_set"] == 1
    assert [(r["set_sha256"], r["opened_by"], r["result_file"]) for r in bench.table(log)[1]] == [(sha, "L9", "a.json"), (sha, "L9", "b.json")]


def test_invented_data_never_looks_like_a_result(tmp_path, own_registers):
    folder = dataset(tmp_path, [claim(n, split="test") for n in range(3)])
    rows = answered(tmp_path, [{"id": f"c{n}", "prediction": "supported"} for n in range(3)])
    with pytest.raises(bench.Refused, match="do not belong"):
        bench.score(folder, "test", rows, own_registers / "results" / "r.json")
    r = bench.score(folder, "test", rows, tmp_path / "r.json", rounds=20)
    assert r["status"].startswith("SYNTHETIC") and "**SYNTHETIC" in (tmp_path / "r.md").read_text(encoding="utf-8")
    assert not bench.table(own_registers / "test_use_log.csv")[1]


def test_a_run_can_be_repeated(tmp_path):
    folder = dataset(tmp_path, [claim(n, "supported" if n % 3 else "mixed") for n in range(20)])
    rows = [{"id": f"c{n}", "prediction": "supported" if n % 4 else "mixed"} for n in range(20)]
    before = [(p, p.read_bytes()) for p in folder.iterdir()]
    a, b, c = scored(tmp_path, folder, rows), scored(tmp_path, folder, rows, "b.json"), scored(tmp_path, folder, rows, "c.json", seed=5)
    assert a["figures"] == b["figures"] != c["figures"] and a["dataset"] == b["dataset"]
    assert all(p.read_bytes() == raw for p, raw in before)
    saved = json.loads((tmp_path / "result.json").read_text(encoding="utf-8"))
    assert saved == a
    assert a["dataset"]["version"] == "1.0.0" and len(a["dataset"]["sha256"]) == 64 and a["answers"] | ANSWERS == a["answers"] and len(a["answers"]["sha256"]) == 64
    assert a["run"].keys() >= {"tool", "tool_sha256", "code_commit", "seed", "rounds", "at"} and a["definitions"] and a["run"]["seed"] == bench.SEED
    with pytest.raises(bench.Refused, match="never overwritten"):
        scored(tmp_path, folder, rows)


def test_report_page(tmp_path):
    folder = dataset(tmp_path, [claim(n) for n in range(3)])
    r = scored(tmp_path, folder, [{"id": "c0", "prediction": "supported"}, {"id": "c1", "prediction": "mixed"}])
    text = (tmp_path / "result.md").read_text(encoding="utf-8")
    assert "| outcomes, accuracy | 0.5 |" in text and "1 of 2 (few)" in text and "- c2: no answer" in text and r["dataset"]["sha256"] in text
    assert "zor0" not in text + (tmp_path / "result.json").read_text(encoding="utf-8")  # no texts in results


def test_command_line(tmp_path):
    """The real registers and development data where present: the audit is written even when it finds problems."""
    folder = dataset(tmp_path, [claim(0), claim(0)])
    out = tmp_path / "audit.json"
    run = lambda: subprocess.run([sys.executable, str(ROOT / "research" / "benchmark" / "evaluate.py"), "check", str(folder), "--out", str(out)], capture_output=True, text=True, encoding="utf-8")  # noqa: E731
    assert run().returncode == 1 and "c0: used for 2 records" in json.loads(out.read_text(encoding="utf-8"))["problems"]
    assert "never overwritten" in run().stderr


def test_templates_fit_the_tool():
    folder = ROOT / "research" / "benchmark" / "templates"
    for kind, name in (("claims", "claims.csv"), ("passages", "passages.csv"), ("fusion", "fusion_cases.csv"), ("media", "media_manifest.csv")):
        names, rows = bench.table(folder / name)
        assert not rows and set(bench.KINDS[kind][0]) <= set(names)
    assert set(json.loads((folder / "dataset.json").read_text(encoding="utf-8"))) == set(bench.CARD)
    assert set(json.loads((folder / "answers.json").read_text(encoding="utf-8"))) == set(bench.ANSWER_CARD)
