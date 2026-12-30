"""M16: relations between stored evidence. Media models are faked; the workflow, the database and the report are real."""

import json

import pytest

from app.cef import cross_modal, fusion
from app.models.audio import speech
from app.models.image import understanding
from app.models.video import frames, temporal
from app.services import provenance, report
from tests.helpers import encode, mp4, photo, wav
from tests.test_claims import hit, providers  # noqa: F401  (fixture)
from tests.test_workflow import TOWER, client, investigate, supported

STANCES = set(report.STANCES)


def connected(run) -> dict:
    """The saved layer, after checking what must hold for every investigation."""
    r = run["report"]
    data = r["cross_modal"]
    records = {x["id"]: x for x in data["records"]}
    assert len(records) == len(data["records"])
    claims, files, sources = {c["id"] for c in r["claims"]}, {m["evidence_id"] for m in r["media"]}, {x["source_id"] for x in data["records"]}
    for x in data["records"]:
        assert x["investigation_id"] == run["investigation_id"] and x["reference"]["id"] and x["summary"]
        assert x["claim_id"] in claims | {None} and x["evidence_id"] in files | {None} and bool(x["evidence_id"]) != bool(x["source_id"])
    for x in data["relations"]:
        assert x["stance"] in STANCES and x["explanation"]
        assert set(x["evidence"]) <= records.keys()
        assert {x["from"], x["to"]} <= claims | files | sources | {None}
        assert x["evidence"] or x["stance"] in ("unavailable", "missing_modality", "insufficient"), x  # nothing is stated without evidence
        assert x["type"] == "passage" or x["stance"] != "contradicting"  # only a text source can contradict a claim
        assert x["type"] in ("passage", "credentials") or x["stance"] != "supporting"
    for group in data["shared_origin"]:
        assert len(group["evidence"]) > 1 and set(group["evidence"]) <= records.keys()
    nodes = {n["id"] for n in r["graph"]["nodes"]}
    assert all({e["from"], e["to"]} <= nodes for e in r["graph"]["edges"])
    ids = [e["relation_id"] for e in r["graph"]["edges"] if "relation_id" in e]
    assert len(ids) == len(set(ids)) and set(ids) <= {x["id"] for x in data["relations"]}
    page = client.get(f"/api/runs/{run['id']}/report.html").text
    assert "How the evidence connects" in page and all(f"{x['id']}: <b>" in page for x in data["relations"] if x["type"] != "passage")
    return data


def stances(data, type) -> list[str]:
    return [x["stance"] for x in data["relations"] if x["type"] == type]


PNG, WAV = ("a.png", encode(photo())), ("b.wav", wav())


def test_text_only(providers, fake_nlp):  # noqa: F811
    supported(providers, fake_nlp)
    data = connected(investigate(claim=TOWER))
    assert set(stances(data, "passage")) == {"supporting"} and stances(data, "connection") == ["missing_modality"]
    [first, _] = data["records"]
    assert first["nature"] == "quote" and first["raw_scores"]["entailment"] == 0.95 and first["provenance"]["url"].startswith("https://")


def test_image_only(fake_media):
    data = connected(investigate(PNG))
    assert stances(data, "connection") == ["missing_modality"] and not stances(data, "picture")
    [image] = [r for r in data["records"] if r["id"].endswith(":image")]
    assert (image["provider"], image["version"], image["classification"], image["raw_scores"]["model_output"]) == ("fake", "0", "likely_ai", 4.0)
    assert image["claim_id"] is None and image["time_range"] is None  # not invented


def test_audio_only(fake_media):
    data = connected(investigate(WAV))
    [voice] = [r for r in data["records"] if r["id"].endswith(":voice")]
    assert (voice["provider"], voice["time_range"]) == (speech.REPO, [0.0, 3.0])
    assert "sound_and_picture" not in {x["type"] for x in data["relations"]}


@pytest.mark.parametrize("sound, timing", [(True, "insufficient"), (False, "missing_modality")])
def test_video_only(fake_media, sound, timing):
    data = connected(investigate(("a.mp4", mp4(sound=sound))))
    assert stances(data, "sound_and_picture") == [timing] and stances(data, "lip_sync") == ["unavailable"]
    [shots] = [r for r in data["records"] if r["id"].endswith(":frames")]
    assert shots["provider"] in frames.CARD["detector"] and 0 <= shots["time_range"][0] < shots["time_range"][1] <= 2


@pytest.mark.parametrize("similarity, stance", [(1.0, "contextual"), (-1.0, "unrelated")])
def test_text_and_image(fake_media, providers, fake_nlp, similarity, stance):  # noqa: F811
    supported(providers, fake_nlp)
    fake_media["similarity"] = similarity
    data = connected(investigate(PNG, claim=TOWER))
    [picture] = [x for x in data["relations"] if x["type"] == "picture"]
    assert picture["stance"] == stance and picture["evidence"][0].startswith(picture["from"]) and picture["to"] == picture["claim_id"]
    assert ("does not confirm" if stance == "contextual" else "does not make the picture fake") in picture["explanation"]
    conflicts = [x for x in data["relations"] if x["type"] == "findings" and x["stance"] == "disagreement"]
    assert len(conflicts) == (stance == "unrelated")
    for c in conflicts:  # leads back to both quoted passages and to the picture comparison
        assert sum(i.startswith("passage:") for i in c["evidence"]) == 2 and any(":match:" in i for i in c["evidence"])


@pytest.mark.parametrize("file", [WAV, ("a.mp4", mp4(sound=True))], ids=["audio", "video"])
def test_text_with_sound_or_video_is_not_connected(fake_media, providers, fake_nlp, file):  # noqa: F811
    supported(providers, fake_nlp)
    data = connected(investigate(file, claim=TOWER))
    [row] = [x for x in data["relations"] if x["type"] == "transcript"]
    assert row["stance"] == "unavailable" and row["claim_id"] is None and row["to"] is None


def test_conflicts_across_everything_leave_the_outcome_alone(fake_media, providers, fake_nlp, monkeypatch):  # noqa: F811
    supported(providers, fake_nlp)
    fake_nlp["never"] = {"entailment": 0.01, "neutral": 0.04, "contradiction": 0.95}
    providers["web"].append(hit("https://apnews.com/tower", "The Eiffel Tower in Paris was never completed in 1889, officials said.", title="Doubt"))
    fake_media["similarity"] = -1.0
    files = (PNG, WAV, ("a.mp4", mp4(sound=True)))
    whole = investigate(*files, claim=TOWER)
    data = connected(whole)
    assert {"supporting", "contradicting"} <= set(stances(data, "passage")) and stances(data, "picture") == ["unrelated"]
    [pair] = [x for x in data["relations"] if x["type"] == "picture_and_video"]
    assert len(pair["evidence"]) == 2 and "one opinion, not two" in pair["explanation"]
    [edge] = [e for e in whole["report"]["graph"]["edges"] if e["relation"].startswith("picture_and_video")]
    assert (edge["from"], edge["to"]) == (pair["from"], pair["to"])
    monkeypatch.setattr(cross_modal, "connect", lambda *a: 1 / 0)
    without = investigate(*files, claim=TOWER)
    assert without["status"] == whole["status"] == "completed" and without["report"]["cross_modal"] is None
    plain = lambda r: ([(c["text"], c["outcome"], c["explanation"], c["strength"]) for c in r["claims"]], r["fusion"]["assessment"], [f["finding"] for f in r["fusion"]["findings"]])  # noqa: E731
    assert plain(whole["report"]) == plain(without["report"])
    assert "Not saved in this report" in client.get(f"/api/runs/{without['id']}/report.html").text


def test_same_model_and_same_file_are_not_separate_confirmations(fake_media):
    data = connected(investigate(PNG, ("copy.png", PNG[1])))
    assert {g["kind"] for g in data["shared_origin"]} == {"model", "file"}
    assert all(len(g["evidence"]) == 2 for g in data["shared_origin"])


def test_repeated_passages_count_as_one_source(providers, fake_nlp):  # noqa: F811
    supported(providers, fake_nlp)
    text = "The Eiffel Tower in Paris was finished in 1889 for the World Fair."
    providers["web"] = [hit("https://reuters.com/a", text, title="One"), hit("https://reuters.com/b", f"{text} Crowds came to see the opening.", title="Two")]
    data = connected(investigate(claim=TOWER))
    [group] = data["shared_origin"]
    assert group["kind"] == "publisher" and len(group["evidence"]) == 2


def test_missing_source_details_stay_empty(providers, fake_nlp):  # noqa: F811
    supported(providers, fake_nlp)
    for h in providers["web"]:
        h.published_at, h.title = None, ""
    records = connected(investigate(claim=TOWER))["records"]
    assert records and all(r["provenance"]["published_at"] is None and not r["provenance"]["title"] for r in records)


def test_failed_detector_and_failed_comparison(fake_media, providers, fake_nlp, monkeypatch):  # noqa: F811
    supported(providers, fake_nlp)

    def broken(*a):
        raise OSError("weights missing")

    monkeypatch.setattr(speech, "score", broken)
    monkeypatch.setattr(understanding, "similarities", broken)
    monkeypatch.setattr(temporal, "scan", broken)
    run = investigate(PNG, WAV, ("a.mp4", mp4(sound=True)), claim=TOWER)
    assert run["status"] == "partial"
    data = connected(run)
    assert stances(data, "picture") == ["unavailable"] and stances(data, "analysis") == ["unavailable"] and stances(data, "sound_and_picture") == ["unavailable"]
    assert sorted((r["modality"], r["reference"]["part"]) for r in data["records"] if r["status"] == "failed") == [("audio", "voice"), ("video", "track_timing"), ("video", "voice")]
    assert not any(r["raw_scores"] for r in data["records"] if r["status"] == "failed")


def test_partial_investigation(fake_media, providers, fake_nlp, monkeypatch):  # noqa: F811
    providers["web"] = TimeoutError()
    monkeypatch.setattr(provenance, "inspect", lambda *a: 1 / 0)
    run = investigate(PNG, claim=TOWER)
    data = connected(run)
    assert run["status"] == "partial" and stances(data, "research") == ["unavailable"] and stances(data, "origin") == ["unavailable"]


def test_text_without_a_checkable_claim(fake_media):
    assert stances(connected(investigate(PNG, claim="I think it is lovely.")), "connection") == ["insufficient"]


def test_a_note_about_editing_is_not_called_a_conflict():
    """fusion.py lists it as one; the relation says why it may not be."""
    media = [{"evidence_id": "e", "kind": "image", "filename": "a.png", "error": False, "verdict": "likely_ai", "score": 0.9, "reason": "R."}]
    origin = lambda note: [{"evidence_id": "e", "kind": "image", "filename": "a.png", "notes": [note], "metadata": {"Software": "x"}, "claim_checks": []}]  # noqa: E731
    from types import SimpleNamespace as N

    detector = {"detector": {"verdict": "likely_ai", "probability": 0.9, "model": "m", "revision": "r"}}
    case = N(id="i", evidence=[N(id="e", kind="image", filename="a.png", sha256="s", analysis=N(findings=detector, error=None))])
    for note, stance in (("Metadata mentions editing software: gimp.", "insufficient"), ("Metadata mentions an image generator: flux.", "contextual")):
        fused = fusion.fuse([], media, [], origin(note))
        data = cross_modal.connect(case, None, [], origin(note), fused)
        [row] = [x for x in data["relations"] if x["type"] == "findings"]
        assert row["stance"] == stance and row["evidence"] == (["e:image", "e:metadata"])
        assert json.dumps(data)  # can be saved


def test_older_reports_still_open(fake_media):
    r = investigate(PNG)["report"]
    del r["cross_modal"]
    assert "Not saved in this report" in report.to_html(r)


def test_untrusted_text_is_escaped(fake_media):
    run = investigate(("<img src=x onerror=1>.png", PNG[1]))
    connected(run)
    assert "<img" not in client.get(f"/api/runs/{run['id']}/report.html").text
