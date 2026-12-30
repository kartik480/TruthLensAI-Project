import json
from datetime import datetime
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.agents import workflow
from app.cef import fusion
from app.core.config import settings
from app.database.models import Investigation, InvestigationRun
from app.database.session import SessionLocal
from app.main import app
from app.models.audio import speech
from app.models.image import understanding
from app.models.video import frames
from app.services import provenance, report
from app.services.claims import research
from tests.helpers import PNG, encode, finish_analysis, mp4, photo, wav
from tests.test_claims import hit, providers  # noqa: F401  (fixture)

client = TestClient(app)
TOWER = "The Eiffel Tower was completed in 1889 in Paris."


def upload(*files, claim=""):
    return client.post("/api/investigations", data={"claim": claim}, files=[("files", f) for f in files])


def investigate(*files, claim=""):
    created = upload(*files, claim=claim).json()
    run = client.post(f"/api/investigations/{created['id']}/runs")
    assert run.status_code == 202, run.text
    workflow._worker.submit(lambda: None).result(timeout=120)
    return client.get(f"/api/runs/{run.json()['id']}").json()


def supported(script, stance):
    stance["finished"] = {"entailment": 0.95, "neutral": 0.04, "contradiction": 0.01}
    script["web"] = [
        hit("https://reuters.com/tower", "The Eiffel Tower in Paris was finished in 1889 for the World Fair.", title="Tower opens at the fair"),
        hit("https://bbc.co.uk/tower", "Builders finished the Eiffel Tower, completed 1889 Paris, after joining 18,000 iron pieces over two years.", title="How it was built"),
    ]


def shown(run):
    """The status that people see for the investigation of this run, in its page and in the list."""
    i = run["investigation_id"]
    page = client.get(f"/api/investigations/{i}").json()["status"]
    assert next(x for x in client.get("/api/investigations").json() if x["id"] == i)["status"] == page
    return page


def step(run, key):
    return next(s for s in run["trace"] if s["key"] == key)


# --- media ---------------------------------------------------------------------------------------------------------


def test_audio_is_analyzed_and_never_called_genuine(fake_media):
    created = upload(("a.wav", wav())).json()
    finish_analysis()
    found = client.get(f"/api/investigations/{created['id']}").json()["evidence"][0]["analysis"]["findings"]
    assert found["detector"]["verdict"] == "inconclusive"
    assert found["features"]["duration_seconds"] == pytest.approx(3, abs=0.05)
    assert found["features"]["sample_rate"] == 22050
    fake_media["voice"] = 0.95
    created = upload(("a.wav", wav())).json()
    finish_analysis()
    assert client.get(f"/api/investigations/{created['id']}").json()["evidence"][0]["analysis"]["findings"]["detector"]["verdict"] == "likely_synthetic"


def test_silence_is_not_scored(fake_media):
    created = upload(("a.wav", wav(amplitude=0))).json()
    finish_analysis()
    found = client.get(f"/api/investigations/{created['id']}").json()["evidence"][0]["analysis"]["findings"]
    assert found["detector"] == {**found["detector"], "verdict": "not_scored", "score": None}


@pytest.mark.parametrize("sound", [False, True])
def test_video_frames_and_sound(fake_media, sound):
    created = upload(("a.mp4", mp4(sound=sound))).json()
    finish_analysis()
    body = client.get(f"/api/investigations/{created['id']}").json()
    [item] = body["evidence"]
    found = item["analysis"]["findings"]
    assert body["status"] == "completed"
    assert found["summary"]["verdict"] == "likely_ai" and len(found["frames"]) == frames.FRAMES
    assert (found["audio_track"] is not None) is sound
    assert client.get(f"/api/evidence/{item['id']}/frames/0").headers["content-type"] == "image/jpeg"
    assert client.get(f"/api/evidence/{item['id']}/frames/99").status_code == 404


@pytest.mark.parametrize("name, data", [("a.wav", b"RIFF\0\0\0\0WAVEdata"), ("a.mp4", b"\0\0\0\x18ftypmp42" + b"\0" * 64), ("a.mp4", mp4()[:400])])
def test_damaged_media_is_refused(name, data):
    assert upload((name, data)).status_code == 422


def test_few_flagged_frames_are_inconclusive():
    frame = lambda i, p, v: {"index": i, "probability": p, "verdict": v}  # noqa: E731
    clear = [frame(i, 0.01, "likely_not_ai") for i in range(9)]
    assert frames.summarize(clear)["verdict"] == "likely_not_ai"
    assert frames.summarize([*clear, frame(9, 0.99, "likely_ai")])["verdict"] == "inconclusive"
    assert frames.summarize([frame(0, None, "not_scored")])["verdict"] == "not_scored"


# --- image-claim matching -------------------------------------------------------------------------------------------


def test_relation_cutoffs():
    low, high = understanding.CARD["unrelated_below"], understanding.CARD["related_from"]
    assert low < high
    assert [understanding.relation(s) for s in (low - 0.01, low, high - 0.001, high)] == ["unrelated", "unclear", "unclear", "related"]


def test_compare_endpoint(fake_media):
    post = lambda data, claim="A red fox": client.post("/api/image-claim", data={"claim": claim}, files={"file": ("a", data)})  # noqa: E731
    assert post(PNG).json()["relation"] == "related"
    fake_media["similarity"] = -0.1
    body = post(PNG).json()
    assert body["relation"] == "unrelated" and body["subject_mismatch"] == "possible"
    assert post(wav()).status_code == 415 and post(b"text").status_code == 415 and post(PNG, " ").status_code == 422


def test_date_and_place_checks(monkeypatch):
    date = lambda claim, taken: provenance.check_date(claim, taken)["status"]  # noqa: E731
    assert date(TOWER, "2020:01:01 10:00:00") == "unclear"  # 1889 dates the tower, not the photo
    assert date("This photo shows the flood in 2015.", "2020:01:01 10:00:00") == "possible_mismatch"
    assert date("The flood of 2015", "2011:01:01 10:00:00") == "possible_mismatch"  # taken before the event
    assert date("The flood of 2015", "2015:06:01 10:00:00") == "consistent"
    assert date("The flood of 2015", None) == "not_checkable"
    monkeypatch.setattr(provenance, "_place", lambda name: {"Paris": ((48.86, 2.35), "city"), "France": ((47, 2), "country")}.get(name))
    place = lambda names, gps: provenance.check_place(names, gps)["status"]  # noqa: E731
    assert place(["Paris"], (48.8, 2.3)) == "consistent"
    assert place(["Paris"], (40.7, -74.0)) == "possible_mismatch"
    assert place(["France"], (40.7, -74.0)) == place(["Nowhere"], (1.0, 1.0)) == place(["Paris"], None) == "not_checkable"


# --- fusion --------------------------------------------------------------------------------------------------------


def claim(outcome="supported", complete=True, **kw):
    return {"id": "c1", "category": "verifiable", "outcome": outcome, "complete": complete, "explanation": "Because.", "strength": "strong", "urls": ["https://a.example"], **kw}


def media(verdict="likely_not_ai", **kw):
    return {"evidence_id": "e1", "kind": "image", "filename": "a.png", "error": False, "verdict": verdict, "score": 0.5, "reason": "Reason.", **kw}


def link(relation):
    return {"evidence_id": "e1", "claim_id": "c1", "similarity": 0.1, "relation": relation}


@pytest.mark.parametrize("claims, files, links, label, level", [
    ([claim()], [media()], [link("related")], "supported_no_concerns", "strong"),
    ([claim("contradicted")], [media()], [link("related")], "claim_contradicted", "strong"),
    ([claim("contradicted")], [media("likely_ai")], [], "claim_contradicted", "strong"),
    ([claim()], [media("likely_ai")], [link("related")], "media_likely_synthetic", "moderate"),
    ([claim()], [media()], [link("unrelated")], "possible_out_of_context", "weak"),
    ([claim("mixed")], [], [], "conflicting_evidence", "none"),
    ([claim(), claim("contradicted", id="c2")], [], [], "conflicting_evidence", "none"),
    ([claim(None, False)], [media("inconclusive")], [], "insufficient_evidence", "none"),
    ([claim(), claim("inconclusive", id="c2")], [], [], "supported_no_concerns", "moderate"),  # missing evidence caps the level
])
def test_fusion_assessment(claims, files, links, label, level):
    a = fusion.fuse(claims, files, links, [])["assessment"]
    assert (a["label"], a["support_level"]) == (label, level)


def test_picture_of_one_claim_is_not_a_concern_for_the_others():
    links = [link("related"), {**link("unrelated"), "claim_id": "c2"}]
    assert fusion.fuse([claim(), claim(id="c2")], [media()], links, [])["assessment"]["label"] == "supported_no_concerns"


@pytest.mark.parametrize("voice, expected", [("likely_synthetic", "likely_synthetic"), ("inconclusive", "likely_not_ai")])
def test_flagged_voice_in_a_video_reaches_the_assessment(voice, expected):
    found = {"summary": {"verdict": "likely_not_ai", "median_probability": 0.1, "reason": "0 of 12 frames."}, "audio_track": {"detector": {"verdict": voice}}}
    video = SimpleNamespace(id="e1", kind="video", filename="a.mp4", analysis=SimpleNamespace(findings=found))
    item = report.media_input(video)
    assert item["verdict"] == expected
    label = fusion.fuse([], [item], [], [])["assessment"]["label"]
    assert (label == "media_likely_synthetic") is (voice == "likely_synthetic")


def test_fusion_reports_conflicts_and_gaps():
    fused = fusion.fuse([claim()], [media(kind="video")], [link("unrelated")], [])
    assert len(fused["contradictions"]) == 1
    assert any("Video and audio content" in m for m in fused["missing_evidence"])
    assert any("No media" in m for m in fusion.fuse([claim()], [], [], [])["missing_evidence"])


# --- workflow ------------------------------------------------------------------------------------------------------


def test_full_workflow(fake_media, fake_detector, providers, fake_nlp):  # noqa: F811
    fake_detector.update(verdict="likely_not_ai", probability=0.01)
    supported(providers, fake_nlp)
    run = investigate(("a.png", encode(photo())), ("b.wav", wav()), claim=TOWER)
    assert run["status"] == shown(run) == "completed", run["trace"]
    assert [s["key"] for s in run["trace"]] == list(workflow.FUNCTIONS)
    r = run["report"]
    assert r["claims"][0]["outcome"] == "supported"
    assert r["links"][0]["relation"] == "related"
    assert {s["url"] for s in r["sources"]} == {"https://reuters.com/tower", "https://bbc.co.uk/tower"}
    ids = {n["id"] for n in r["graph"]["nodes"]}
    assert all(e["from"] in ids and e["to"] in ids for e in r["graph"]["edges"])
    assert {n["type"] for n in r["graph"]["nodes"]} == {"claim", "image", "audio", "source", "provenance"}
    page = client.get(f"/api/runs/{run['id']}/report.html")
    assert "attachment" in page.headers["content-disposition"] and "https://reuters.com/tower" in page.text
    assert client.get(f"/api/runs?investigation_id={run['investigation_id']}").json()[0]["assessment"] == r["fusion"]["assessment"]["title"]


def test_media_only_and_opinion_only_skip_research(fake_media, monkeypatch):
    monkeypatch.setattr(research, "search", lambda claim: pytest.fail("no provider may be called"))
    run = investigate(("a.png", PNG))
    assert run["status"] == "completed"
    assert step(run, "source_research")["status"] == step(run, "claim_verification")["status"] == "skipped"
    assert run["report"]["fusion"]["assessment"]["label"] == "media_likely_synthetic"
    run = investigate(claim="I think it is lovely.")
    assert step(run, "source_research")["status"] == "skipped" and run["report"]["fusion"]["assessment"]["label"] == "insufficient_evidence"


def test_provider_failure_is_retried_then_reported(providers, monkeypatch):  # noqa: F811
    calls = []
    monkeypatch.setitem(research.PROVIDERS, "web", lambda q: calls.append(q) or (_ for _ in ()).throw(TimeoutError()))
    run = investigate(claim=TOWER)
    assert run["status"] == shown(run) == "partial"
    assert (step(run, "source_research")["status"], step(run, "source_research")["attempt"]) == ("partial", 2)
    assert calls and run["report"]["fusion"]["assessment"]["label"] == "insufficient_evidence"
    assert run["report"]["sources"] == []
    assert "did not answer" in run["report"]["fusion"]["assessment"]["uncertainty"][0]


def test_report_names_services_without_a_key(providers, fake_nlp, monkeypatch):  # noqa: F811
    supported(providers, fake_nlp)
    everything = investigate(claim=TOWER)
    assert "research service" not in " ".join(everything["report"]["fusion"]["assessment"]["uncertainty"])
    monkeypatch.setattr(settings, "google_factcheck_api_key", None)
    run = investigate(claim=TOWER)
    note = run["report"]["fusion"]["assessment"]["uncertainty"][0]
    assert note.startswith("Not every research service was searched: ") and "(no API key)" in note
    assert run["report"]["fusion"]["assessment"]["label"] == everything["report"]["fusion"]["assessment"]["label"]
    assert note in client.get(f"/api/runs/{run['id']}/report.html").text


def test_failed_agent_is_retried_within_the_limit(fake_media, monkeypatch):
    real, seen = workflow.FUNCTIONS["provenance"], []

    def flaky(*args):
        seen.append(1)
        if len(seen) == 1:
            raise RuntimeError("once")
        return real(*args)

    monkeypatch.setitem(workflow.FUNCTIONS, "provenance", flaky)
    run = investigate(("a.png", PNG))
    assert run["status"] == "completed" and step(run, "provenance")["attempt"] == 2
    monkeypatch.setitem(workflow.FUNCTIONS, "provenance", lambda *a: seen.append(1) or 1 / 0)
    seen.clear()
    run = investigate(("a.png", PNG))
    assert run["status"] == shown(run) == "partial" and len(seen) == workflow.MAX_ATTEMPTS
    assert step(run, "provenance")["status"] == "failed" and run["report"]


def test_failed_reasoning_gives_no_report(fake_media, monkeypatch):
    monkeypatch.setattr(fusion, "fuse", lambda *a: 1 / 0)
    run = investigate(("a.png", PNG))
    assert run["status"] == shown(run) == "failed" and run["report"] is None
    assert client.get(f"/api/runs/{run['id']}/report.html").status_code == 409


def test_second_run_reuses_finished_research(providers, fake_nlp, monkeypatch):  # noqa: F811
    supported(providers, fake_nlp)
    first = investigate(claim=TOWER)
    monkeypatch.setattr(research, "search", lambda claim: pytest.fail("research must be reused"))
    client.post(f"/api/investigations/{first['investigation_id']}/runs")
    workflow._worker.submit(lambda: None).result(timeout=60)
    [latest, _] = client.get(f"/api/runs?investigation_id={first['investigation_id']}").json()
    assert latest["status"] == "completed"


def test_interrupted_run_restarts_and_a_running_one_is_not_doubled(fake_media):
    created = upload(("a.png", PNG)).json()
    with SessionLocal() as db:
        run = InvestigationRun(investigation_id=created["id"])
        db.add(run)
        db.commit()
    workflow._active.add(run.id)
    assert client.post(f"/api/investigations/{created['id']}/runs").status_code == 409
    workflow.request_stop()
    workflow.execute(run.id)
    assert client.get(f"/api/runs/{run.id}").json()["status"] == "running"
    workflow.resume_unfinished()
    workflow._worker.submit(lambda: None).result(timeout=60)
    assert client.get(f"/api/runs/{run.id}").json()["status"] == "completed"


def test_unknown_ids():
    assert client.post("/api/investigations/nope/runs").status_code == client.get("/api/runs/nope").status_code == 404


def test_report_page_escapes_untrusted_text(fake_media, providers, fake_nlp):  # noqa: F811
    supported(providers, fake_nlp)
    run = investigate(("<img src=x>.png", PNG), claim=TOWER)
    r = run["report"]
    r["sources"][0].update(title="<script>alert(1)</script>", url="javascript:alert(1)")
    page = report.to_html(r)
    assert "<script" not in page and "<img" not in page and 'href="javascript' not in page


def test_report_page_groups_findings_by_claim():
    long = "Long claim " + "x" * 400
    claims = [{"id": i, "text": text, "category": "verifiable", "outcome": o, "complete": o is not None, "explanation": f"Why {i}."}
              for i, text, o in (("a", "Open <dam>.", "supported"), ("b", "Closed dam.", "contradicted"), ("c", "Old dam.", "mixed"), ("d", long, "inconclusive"), ("e", "Blue dam.", None))]
    rows = [("F3", "c", "conflict", "Age differs."), ("F2", "b", "against", "Says open."), ("F1", "a", "supports", "Two say open."),
            ("F4", "d", "missing", "Nothing found."), ("F5", None, "authenticity_concern", "a.jpg looks generated."), ("F6", "gone", "against", "Orphan."),
            ("F7", "a", "supports", "A photo too."), ("F8", "b", "against", "A log too.")]
    findings = [{"id": i, "claim_id": c, "signal": s, "finding": f, "component": "check"} for i, c, s, f in rows]
    quotes = [{"claim_id": c, "relation": r, "excerpt": x, "rating": None} for c, r, x in (("a", "supports", "It is open."), ("b", "contradicts", "Not closed."), ("gone", "contradicts", "Lost."))]
    r = {
        "investigation_id": "i", "generated_at": "2026-12-29T10:00:00", "claims": claims, "media": [], "steps": [], "limitations": [], "models": {},
        "links": [{"claim_id": "a", "evidence_id": "m", "relation": "related", "similarity": 0.1}, {"claim_id": "gone", "evidence_id": "m", "relation": "unclear", "similarity": 0.05}],
        "sources": [{"id": "s", "url": "https://x.org/a", "title": "Dam news", "publisher": "p", "published_at": None, "relations": quotes},
                    {"id": "bare", "url": "https://x.org/bare", "title": "", "publisher": "", "published_at": None, "relations": [{**quotes[0], "excerpt": "Bare."}]}],
        "fusion": {"assessment": {"title": "T", "explanation": "Why.", "support_level": "none", "basis": ["F1", "F2"], "uncertainty": []}, "findings": findings,
                   "contradictions": [{"from": "F2", "to": "F5", "explanation": "They differ."}, {"from": "F5", "to": "F6", "explanation": "Unclear."}], "missing_evidence": ["Nothing found.", "No media."]},
    }
    before = json.dumps(r)
    page = report.to_html(r)
    assert json.dumps(r) == before  # the saved report is only read
    part = lambda title: page.split(f"<h2>{title}</h2>")[1].split("<h2>")[0]  # noqa: E731
    sections = part("Claims and findings").split("<section>")[1:]
    wanted = [("Claim 1: Open &lt;dam&gt;.", "<b>supported</b>", "F1, check: <b>Supports this claim</b><br>Two say open.", "F7, check: <b>Supports this claim</b><br>A photo too."), ("Claim 2: Closed dam.", "<b>contradicted</b>", "F2, check: <b>Contradicts this claim</b><br>Says open.", "F8, check: <b>Contradicts this claim</b><br>A log too."), ("Claim 3: Old dam.", "<b>mixed</b>", "F3, check: <b>Sources disagree about this claim</b><br>Age differs."),
              (f"Claim 4: {long}", "<b>inconclusive</b>", "F4, check: <b>No usable finding</b><br>Nothing found."), ("Claim 5: Blue dam.", "<b>no outcome saved</b> (research incomplete)", "None."), ("Claim association unavailable", "F5, check: <b>Authenticity concern</b><br>a.jpg looks generated.", "F6, check: <b>Contradicts an unknown claim</b><br>Orphan.")]
    assert len(sections) == len(wanted)
    for n, texts in enumerate(wanted):
        assert all(t in sections[n] for t in texts), sections[n]
        assert not any(f"{i}, " in sections[n] for i, *_ in rows if not any(t.startswith(i) for t in texts))
    against = part("Contradicting sources").split("<section>")[1:]
    assert "Claim 2: Closed dam." in against[0] and "Not closed." in against[0] and "Lost." not in against[0]
    assert "Claim association unavailable" in against[1] and "Lost." in against[1]
    assert "Claim 1:" in part("Supporting sources") and part("Background sources") == "<p>None.</p>"
    assert "Claims behind this assessment</b><br>Claim 1: Open &lt;dam&gt;. <b>supported</b><br>Claim 2: Closed dam. <b>contradicted</b></p>" in page
    assert "They differ.<br>Claim 2: Closed dam.</li>" in page and "Unclear.<br>Claim association unavailable</li>" in page
    assert f"Nothing found.<br>Claim 4: {long}</li><li>No media.</li>" in page
    assert "Claim 1: Open &lt;dam&gt;.<br><b>related</b>" in page and "Claim association unavailable<br><b>unclear</b>" in page
    assert "https://x.org/bare (unknown publisher, no date)<br>" in part("Supporting sources")
    assert "p,h3{overflow-wrap:anywhere}" in page and "section,li{break-inside:avoid}" in page


def test_repeated_file_is_noticed(fake_media):
    data = encode(photo(seed=77))
    first = upload(("a.png", data), ("same.png", data)).json()
    finish_analysis()
    run = investigate(("b.png", data))
    assert [s["investigation_id"] for s in run["report"]["provenance"][0]["seen_in"]] == [first["id"]]
    assert run["report"]["provenance"][0]["seen_in"][0]["created_at"].endswith("+00:00")


def test_gpu_failure_falls_back_to_cpu(monkeypatch):
    import torch

    class Broken(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.where, self.dtype = "cuda", torch.float32
            self.config = type("C", (), {"id2label": {0: "real", 1: "fake"}})

        @property
        def device(self):
            return torch.device(self.where)

        def to(self, device, dtype=None):
            self.where = device
            return self

        def forward(self, x):
            if self.where == "cuda":
                raise RuntimeError("CUDA out of memory")
            return type("O", (), {"logits": torch.tensor([[0.0, 2.0]])})

    monkeypatch.setattr(torch.Tensor, "to", lambda self, *a, **k: self)
    monkeypatch.setattr(speech, "_model", Broken())
    assert speech.score(wav_samples()) == pytest.approx(0.8808, abs=1e-3)


def wav_samples():
    import numpy as np

    return np.sin(np.arange(16000) / 9).astype(np.float32)


def test_shown_status_follows_the_newest_run_without_changing_saved_data(fake_media):
    before = client.get("/api/stats").json()
    created = upload(("a.png", PNG)).json()
    finish_analysis()
    run = {"investigation_id": created["id"]}
    assert shown(run) == "completed"  # saved before runs existed: the stored status still counts
    for minute, status, expected in [(1, "partial", "partial"), (2, "failed", "failed"), (3, "completed", "completed"), (4, "running", "processing"), (0, "failed", "processing")]:
        with SessionLocal() as db:
            db.add(InvestigationRun(investigation_id=created["id"], status=status, created_at=datetime(2026, 12, 29, 10, minute)))
            db.commit()
        assert shown(run) == expected
        after = client.get("/api/stats").json()
        assert after[expected] == before[expected] + 1 and after["total"] == before["total"] + 1
    with SessionLocal() as db:
        assert db.get(Investigation, created["id"]).status == "completed"
        db.execute(delete(InvestigationRun).where(InvestigationRun.investigation_id == created["id"]))
        db.commit()


@pytest.mark.parametrize("verdict, expected", [
    ("likely_ai", "above the detector's cut-off."), ("likely_not_ai", "at or below the detector's lower cut-off."),
    ("inconclusive", "between the detector's two cut-offs."),
])
def test_report_page_states_the_cut_off_that_the_verdict_met(verdict, expected):
    saved = media(verdict, reason=report.AI_REASON.format(0.5))
    assert report._reason(saved) == f"the AI-generation score is 50%, {expected}"
    assert saved["reason"] == report.AI_REASON.format(0.5)
