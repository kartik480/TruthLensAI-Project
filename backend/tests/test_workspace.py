"""What the investigation workspace reads: playback, list counts and the downloaded report."""

import json

import pytest
from fastapi.testclient import TestClient

from app.agents import workflow
from app.database.models import Evidence
from app.database.session import SessionLocal
from app.main import app
from app.services import report
from app.services.uploads import evidence_path
from tests.helpers import PNG, finish_analysis, wav
from tests.test_claims import providers  # noqa: F401  (fixture)
from tests.test_workflow import TOWER, investigate, supported, upload

client = TestClient(app)


def part(page, title):
    return page.split(f"<h2>{title}</h2>")[1].split("<h2>")[0]


def test_recordings_can_be_played_in_parts_and_only_by_this_site(fake_media):
    created = upload(("a.wav", wav()), ("b.png", PNG)).json()
    finish_analysis()
    sound, picture = (f"/api/evidence/{e['id']}/media" for e in created["evidence"])
    whole = client.get(sound)
    assert whole.content == wav() and whole.headers["content-type"] == "audio/wav"
    assert whole.headers["x-content-type-options"] == "nosniff" and whole.headers["cross-origin-resource-policy"] == "same-origin"
    some = client.get(sound, headers={"range": "bytes=0-9"})
    assert some.status_code == 206 and some.content == wav()[:10]
    assert client.get(picture).status_code == client.get("/api/evidence/nope/media").status_code == 404
    with SessionLocal() as db:
        for e in created["evidence"]:
            evidence_path(db.get(Evidence, e["id"])).unlink()
    assert client.get(sound).status_code == client.get(picture.replace("media", "image")).status_code == 404


def test_the_list_counts_only_what_the_report_holds(providers, fake_nlp, monkeypatch):  # noqa: F811
    supported(providers, fake_nlp)
    run = investigate(claim=TOWER)
    [row] = client.get(f"/api/runs?investigation_id={run['investigation_id']}").json()
    passages = [x for s in run["report"]["sources"] for x in s["relations"]]
    assert (row["claims"], row["passages"], row["sources"], row["unfinished"]) == (1, len(passages), len(run["report"]["sources"]), []) and passages
    monkeypatch.setitem(workflow.FUNCTIONS, "evidence_reasoning", lambda *a: 1 / 0)
    failed = investigate(claim=TOWER)
    [row] = client.get(f"/api/runs?investigation_id={failed['investigation_id']}").json()
    assert row["claims"] is row["passages"] is row["sources"] is None and "Evidence Reasoning Agent" in row["unfinished"]


def test_the_download_states_its_status_claims_and_sources(providers, fake_nlp):  # noqa: F811
    supported(providers, fake_nlp)
    run = investigate(claim=TOWER)
    page = client.get(f"/api/runs/{run['id']}/report.html").text
    assert "<th scope=row>Status</th><td>Completed</td>" in page and "Steps that did not finish" not in page
    assert TOWER in part(page, "Submitted text")
    assert f"<td>Claim 1: {TOWER}</td><td><b>supported</b></td><td>2</td><td>0</td><td>0</td>" in part(page, "Claim summary")
    x = run["report"]["sources"][0]["relations"][0]
    assert f"[E{x['position']}] <q>" in part(page, "Supporting sources")
    references = part(page, "Source references")
    assert references.count("<li>") == 2 and "Web search (Tavily)" in references and "Retrieved: 20" in references


def test_a_partial_download_says_so(providers, monkeypatch):  # noqa: F811
    monkeypatch.setitem(workflow.FUNCTIONS, "source_research", lambda *a: 1 / 0)
    run = investigate(claim=TOWER)
    page = client.get(f"/api/runs/{run['id']}/report.html").text
    assert "<td>Partial: at least one step did not finish" in page and "Source Research Agent: failed" in part(page, "Steps that did not finish")
    assert part(page, "Source references") == "<p>None.</p>"


def test_an_older_report_is_shown_without_guessing(providers, fake_nlp):  # noqa: F811
    supported(providers, fake_nlp)
    old = investigate(claim=TOWER)["report"]
    for s in old["sources"]:
        del s["date_kind"], s["provider"]
        s.update(published_at=None, retrieved_at=None, publisher="")
        for x in s["relations"]:
            del x["position"]
    before = json.dumps(old)
    page = report.to_html(old, {"status": "partial", "opened": None, "started": None, "finished": None})
    assert json.dumps(old) == before
    assert "older report did not save them" in page and "<th scope=row>Run finished</th><td>not recorded</td>" in page
    references = part(page, "Source references")
    assert "Publisher: not available" in references and "Publication date not available" in references and "Retrieved: not recorded" in references


@pytest.mark.parametrize("field", ["title", "publisher", "published_at", "url"])
def test_the_download_escapes_every_source_field(providers, fake_nlp, field):  # noqa: F811
    supported(providers, fake_nlp)
    r = investigate(claim=TOWER)["report"]
    r["claim_text"] = r["sources"][0][field] = r["sources"][0]["relations"][0]["rating"] = "<script>"
    assert "<script" not in report.to_html(r)
