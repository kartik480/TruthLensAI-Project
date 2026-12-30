"""What happens when steps, services, files, the database or the whole server fail."""

import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app import main
from app.agents import workflow
from app.core.config import settings
from app.database.models import ClaimAssessment, ClaimRun, Evidence, InvestigationRun
from app.database.session import SessionLocal, engine
from app.services import analysis, provenance
from app.services.claims import extract, pipeline
from app.services.uploads import evidence_path
from tests.helpers import PNG, encode, finish_analysis, photo
from tests.test_claims import finish_research, providers, research_run, submit  # noqa: F401  (fixture)
from tests.test_workflow import TOWER, investigate, shown, step, supported, upload

client = TestClient(main.app)
BOTH = f"{TOWER} The Berlin Wall fell in November 1989."


def start(investigation_id):
    return client.post(f"/api/investigations/{investigation_id}/runs")


def finish_runs():
    workflow._worker.submit(lambda: None).result(timeout=60)


def get(run_id):
    return client.get(f"/api/runs/{run_id}").json()


def uncertainty(run):
    return " ".join(run["report"]["fusion"]["assessment"]["uncertainty"])


def crash(*_, **__):
    raise RuntimeError("private detail")


@pytest.fixture
def held_media():
    """Keeps the media worker busy, as a model that never answers would."""
    release = threading.Event()
    yield lambda: analysis.submit(release.wait, 30)
    release.set()
    finish_analysis()


# --- one or several steps fail ---


def test_one_failed_step_keeps_the_others(fake_media, providers, fake_nlp, monkeypatch):  # noqa: F811
    supported(providers, fake_nlp)
    monkeypatch.setitem(workflow.FUNCTIONS, "provenance", crash)
    run = investigate(("a.png", PNG), claim=TOWER)
    assert run["status"] == shown(run) == "partial"
    assert run["report"]["claims"][0]["outcome"] == "supported" and len(run["report"]["sources"]) == 2 and run["report"]["links"]
    assert "Provenance Agent did not finish" in uncertainty(run) and "private detail" not in json.dumps(run)
    assert "Provenance Agent did not finish" in client.get(f"/api/runs/{run['id']}/report.html").text


def test_several_failed_steps_invent_nothing(fake_media, providers, fake_nlp, monkeypatch):  # noqa: F811
    supported(providers, fake_nlp)
    for name in ("image_analysis", "provenance", "source_research"):
        monkeypatch.setitem(workflow.FUNCTIONS, name, crash)
    run = investigate(claim=TOWER)  # no file: two of the three are not needed
    assert [step(run, k)["status"] for k in ("image_analysis", "provenance", "source_research")] == ["skipped", "skipped", "failed"]
    assert run["status"] == "partial"
    assert run["report"]["fusion"]["assessment"]["label"] == "insufficient_evidence"
    assert run["report"]["sources"] == [] and run["report"]["claims"][0]["outcome"] is None
    assert [f["signal"] for f in run["report"]["fusion"]["findings"]] == ["missing"]


def test_unread_claims_are_not_reported_as_uncheckable(fake_media, monkeypatch):
    monkeypatch.setattr(extract, "extract", crash)
    run = investigate(("a.png", PNG), claim=TOWER)
    assert run["status"] == "partial" and step(run, "claim_verification")["attempt"] == workflow.MAX_ATTEMPTS
    assert step(run, "source_research")["summary"] == "The claims could not be read, so nothing was researched."
    assert "Claim Verification Agent did not finish" in uncertainty(run)


def test_a_worse_second_attempt_does_not_erase_the_first(fake_media, fake_nlp, providers, monkeypatch):  # noqa: F811
    supported(providers, fake_nlp)
    real, calls = workflow.FUNCTIONS["image_analysis"], []

    def first_partial_then_crash(*args):
        calls.append(1)
        return {**real(*args), "status": "partial", "retry": True} if len(calls) == 1 else crash()

    monkeypatch.setitem(workflow.FUNCTIONS, "image_analysis", first_partial_then_crash)
    run = investigate(("a.png", PNG), claim=TOWER)
    assert len(calls) == 2 and run["status"] == "partial"
    assert len(run["report"]["links"]) == 1
    assert "first result was kept" in step(run, "image_analysis")["summary"]


def test_retries_wait_longer_each_time_and_end(fake_media, monkeypatch):
    waits = []
    monkeypatch.setattr(workflow, "_pause", lambda run_id, seconds: waits.append(seconds))
    monkeypatch.setattr(workflow, "RETRY_WAIT_S", 5)
    monkeypatch.setattr(workflow, "MAX_ATTEMPTS", 3)
    monkeypatch.setitem(workflow.FUNCTIONS, "provenance", crash)
    run = investigate(("a.png", PNG))
    assert waits == [5, 10] and step(run, "provenance")["attempt"] == 3 and run["status"] == "partial"


# --- services ---


@pytest.mark.parametrize("error", [httpx.ReadTimeout("slow"), httpx.ConnectError("down"), ValueError("not JSON")])
@pytest.mark.parametrize("name", ["wikipedia", "web", "fact_check"])
def test_a_failing_service_is_named_and_the_rest_is_kept(providers, fake_nlp, name, error):  # noqa: F811
    supported(providers, fake_nlp)
    hits = providers["web"]
    providers.update({k: hits for k in ("wikipedia", "web") if k != name}, **{name: error})
    run = investigate(claim=TOWER)
    assert run["status"] == "partial" and run["report"]["sources"]
    assert "did not answer" in uncertainty(run) and "Source Research Agent did not finish" in uncertainty(run)
    assert run["report"]["fusion"]["assessment"]["label"] == "insufficient_evidence"  # incomplete research decides nothing


def test_a_failed_retry_keeps_the_evidence_found_before(providers, fake_nlp):  # noqa: F811
    supported(providers, fake_nlp)
    providers["wikipedia"] = httpx.ReadTimeout("slow")
    run = submit(TOWER)
    first = research_run(run)["claims"][0]
    assert len(first["supporting"]) == 2 and not first["assessment"]["research_complete"]
    for name in providers:
        providers[name] = httpx.ReadTimeout("slow")
    assert client.post(f"/api/claim-runs/{run['id']}/retry").status_code == 202
    finish_research()
    again = client.get(f"/api/claim-runs/{run['id']}/assessment").json()
    assert again["status"] == "failed" and again["claims"][0]["supporting"] == first["supporting"]
    assert again["claims"][0]["assessment"] == first["assessment"]


def test_the_database_is_free_while_services_answer(providers, fake_nlp):  # noqa: F811
    supported(providers, fake_nlp)
    providers["wikipedia"] = httpx.ReadTimeout("slow")
    run = submit(TOWER)
    research_run(run)
    written = []

    def write(query):
        with engine.connect() as other:
            other.exec_driver_sql("PRAGMA busy_timeout = 100")
            other.exec_driver_sql("BEGIN IMMEDIATE")  # fails at once if the research holds the lock
            written.append(1)
        return []

    providers["wikipedia"] = write
    client.post(f"/api/claim-runs/{run['id']}/retry")
    finish_research()
    assert written and client.get(f"/api/claim-runs/{run['id']}").json()["status"] == "completed"


def test_unselected_claims_are_mentioned(providers, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "max_research_claims", 1)
    assert "1 more checkable claim(s) were not researched" in step(investigate(claim=BOTH), "source_research")["summary"]


def test_a_place_that_could_not_be_looked_up_is_not_called_imprecise(monkeypatch):
    monkeypatch.setattr(provenance, "_place", crash)
    found = provenance.check_place(["Paris"], (48.8, 2.3))
    assert found["status"] == "not_checkable" and "did not answer" in found["reason"]


# --- slow models and unreadable files ---


def test_model_timeout_ends_partial_and_later_work_is_kept(fake_media, held_media, monkeypatch):
    held_media()
    created = upload(("a.png", PNG)).json()
    monkeypatch.setattr(workflow, "STEP_TIMEOUT_S", 0.2)
    began = time.monotonic()
    run = start(created["id"]).json()
    finish_runs()
    run = get(run["id"])
    assert time.monotonic() - began < 10
    assert run["status"] == "partial" and "restart the backend" in step(run, "image_analysis")["summary"]
    [finding] = [f for f in run["report"]["fusion"]["findings"] if f["component"] == "authenticity check"]
    assert finding["signal"] == "missing"


def test_research_that_is_too_slow_is_said_to_be_unfinished(providers, monkeypatch):  # noqa: F811
    release = threading.Event()
    providers["wikipedia"] = lambda query: release.wait(30) and []
    monkeypatch.setattr(workflow, "STEP_TIMEOUT_S", 0.3)
    try:
        run = investigate(claim=TOWER)
    finally:
        release.set()
    finish_research()
    assert run["status"] == "partial" and "had not finished in time" in step(run, "source_research")["summary"]
    assert run["report"]["fusion"]["assessment"]["label"] == "insufficient_evidence"


@pytest.mark.parametrize("damage, message", [(lambda p: p.unlink(), "missing"), (lambda p: p.write_bytes(PNG[:40]), "Analysis failed")])
def test_a_missing_or_damaged_file_does_not_spoil_the_others(fake_media, damage, message):
    created = upload(("bad.png", PNG), ("good.png", encode(photo()))).json()
    finish_analysis()
    with SessionLocal() as db:
        bad = db.get(Evidence, created["evidence"][0]["id"])
        damage(evidence_path(bad))
        db.delete(bad.analysis)
        db.commit()
    run = start(created["id"]).json()
    finish_runs()
    run = get(run["id"])
    assert run["status"] == "partial" and "bad.png" in step(run, "image_analysis")["summary"]
    assert "good.png" not in step(run, "image_analysis")["summary"]
    [first, second] = client.get(f"/api/investigations/{created['id']}").json()["evidence"]
    assert message in first["analysis"]["error"] and first["analysis"]["findings"] is None and second["analysis"]["findings"]
    assert {m["filename"]: m["verdict"] for m in run["report"]["media"]} == {"bad.png": None, "good.png": "likely_ai"}
    assert [r["filename"] for r in run["report"]["provenance"]][-1] == "good.png"
    assert not list(evidence_path(bad).parent.glob("*.tries"))


def test_a_file_that_crashes_the_server_is_left_out_after_two_tries(fake_media):
    created = upload(("a.png", PNG)).json()
    finish_analysis()
    with SessionLocal() as db:
        evidence = db.get(Evidence, created["evidence"][0]["id"])
        db.delete(evidence.analysis)
        db.commit()
        evidence_path(evidence).with_suffix(".tries").write_bytes(b"..")
    analysis.enqueue(created["id"]).result(30)
    assert start(created["id"]).status_code == 202  # the retry of a new run must not give it fresh tries
    finish_runs()
    found = client.get(f"/api/investigations/{created['id']}").json()
    assert found["status"] == "partial" and "stopped 2 times" in found["evidence"][0]["analysis"]["error"]


# --- the same job twice ---


def test_simultaneous_starts_make_one_run(fake_media, held_media):
    created = upload(("a.png", PNG)).json()
    held_media()
    codes = []
    threads = [threading.Thread(target=lambda: codes.append(start(created["id"]).status_code)) for _ in range(8)]
    [t.start() for t in threads], [t.join() for t in threads]
    assert sorted(codes) == [202] + [409] * 7
    workflow.resume_unfinished()  # must not queue it a second time
    assert len(client.get(f"/api/runs?investigation_id={created['id']}").json()) == 1


def test_simultaneous_research_starts_once(providers):  # noqa: F811
    release, calls = threading.Event(), []
    providers["web"] = lambda query: calls.append(query) or release.wait(20) and []
    run, codes = submit(TOWER), []
    threads = [threading.Thread(target=lambda: codes.append(client.post(f"/api/claim-runs/{run['id']}/research").status_code)) for _ in range(6)]
    [t.start() for t in threads], [t.join() for t in threads]
    pipeline.enqueue(run["id"])
    release.set()
    finish_research()
    assert sorted(codes) == [202] + [409] * 5 and len(calls) == 2  # the two web queries of one claim


def test_a_second_server_on_the_same_storage_is_refused():
    lock = main.claim_storage()
    try:
        with pytest.raises(RuntimeError, match="already using"):
            main.claim_storage()
    finally:
        lock.close()
    main.claim_storage().close()


# --- cancelling ---


def test_cancel_while_a_step_waits_then_run_again(fake_media, held_media):
    created = upload(("a.png", PNG)).json()
    finish_analysis()
    with SessionLocal() as db:
        db.delete(db.get(Evidence, created["evidence"][0]["id"]).analysis)
        db.commit()
    held_media()
    run = start(created["id"]).json()
    while not get(run["id"])["trace"]:
        time.sleep(0.02)
    assert client.post(f"/api/runs/{run['id']}/cancel").status_code == 202
    began = time.monotonic()
    finish_runs()
    ended = get(run["id"])
    assert time.monotonic() - began < 5
    assert ended["status"] == shown(ended) == "cancelled" and ended["report"] is None and ended["finished_at"]
    assert step(ended, "image_analysis")["status"] == "skipped" and "running" not in [s["status"] for s in ended["trace"]]
    assert client.post(f"/api/runs/{run['id']}/cancel").status_code == 409
    assert client.get("/api/stats").json()["cancelled"] >= 1


def test_cancelled_research_keeps_finished_claims_and_continues_later(providers, fake_nlp):  # noqa: F811
    release, asked = threading.Event(), []

    def wikipedia(query):
        asked.append(query)
        if len(asked) == 1:
            assert release.wait(20)
        return []

    providers["wikipedia"] = wikipedia
    created = upload(claim=BOTH).json()
    run = start(created["id"]).json()
    while not asked:
        time.sleep(0.02)
    client.post(f"/api/runs/{run['id']}/cancel")
    finish_runs()
    release.set()
    finish_research()
    assert get(run["id"])["status"] == "cancelled" and len(asked) == 1
    [claims] = client.get(f"/api/claim-runs?investigation_id={created['id']}").json()
    first = client.get(f"/api/claim-runs/{claims['id']}").json()
    assert first["status"] == "failed" and "cancelled" in first["error"]
    assert [bool(c["assessment"]) for c in first["claims"]] == [True, False]
    again = start(created["id"]).json()
    finish_runs()
    assert get(again["id"])["status"] == "completed" and len(asked) == 2  # only the second claim was searched


def test_a_waiting_run_is_cancelled_at_once(fake_media):
    release = threading.Event()
    workflow._worker.submit(release.wait, 30)
    try:
        run = start(upload(("a.png", PNG)).json()["id"]).json()
        assert client.post(f"/api/runs/{run['id']}/cancel").json()["status"] == "cancelled"
    finally:
        release.set()
    finish_runs()
    assert get(run["id"])["status"] == "cancelled" and get(run["id"])["trace"] == []
    assert client.post("/api/runs/nope/cancel").status_code == 404


# --- stuck work, the database and restarts ---


def orphan(trace=()):
    created = upload(("a.png", PNG)).json()
    with SessionLocal() as db:
        run = InvestigationRun(investigation_id=created["id"], trace=list(trace))
        db.add(run)
        db.commit()
    return created["id"], run.id


def test_a_run_nobody_works_on_is_taken_up_again(fake_media):
    investigation_id, run_id = orphan()
    assert start(investigation_id).json()["id"] == run_id
    finish_runs()
    assert get(run_id)["status"] == "completed"
    _, other = orphan()
    assert client.post(f"/api/runs/{other}/cancel").json()["status"] == "cancelled"


def test_a_run_that_keeps_stopping_the_server_is_ended(fake_media):
    trace = lambda n: [{"key": "image_analysis", "agent": "Image Analysis Agent", "status": "running", "summary": "", "restarts": n}]  # noqa: E731
    _, second = orphan(trace(1))
    _, third = orphan(trace(2))
    workflow.resume_unfinished()
    finish_runs()
    assert get(second)["status"] == "completed"
    ended = get(third)
    assert ended["status"] == "failed" and "stopped 3 times" in ended["trace"][0]["summary"] and ended["report"] is None


def test_an_orderly_stop_is_not_counted_against_the_run(fake_media):
    _, run_id = orphan([{"key": "provenance", "agent": "x", "status": "running", "summary": "", "restarts": 1}])
    workflow.request_stop()
    try:
        workflow.execute(run_id)
        assert get(run_id)["status"] == "running" and get(run_id)["trace"] == []
    finally:
        workflow.resume_unfinished()
    finish_runs()
    assert get(run_id)["status"] == "completed"


def test_an_ending_is_stored_even_if_the_database_was_busy(fake_media, monkeypatch):
    real, tries, waited = workflow.SessionLocal, [], []

    def busy_once():
        tries.append(1)
        if len(tries) == 1:
            raise OperationalError("x", {}, Exception("database is locked"))
        return real()

    _, run_id = orphan([{"key": "provenance", "agent": "x", "status": "running", "summary": ""}])
    monkeypatch.setattr(workflow, "SessionLocal", busy_once)
    monkeypatch.setattr(workflow.time, "sleep", waited.append)
    workflow._finish(run_id, "failed", note="Ended.")
    assert waited == [1] and get(run_id)["status"] == "failed" and get(run_id)["trace"][0]["status"] == "failed"


def test_a_crash_of_the_workflow_itself_leaves_no_running_step(fake_media, monkeypatch):
    real = workflow._save_trace
    monkeypatch.setattr(workflow, "_save_trace", lambda run_id, outputs, current=None, restarts=0: crash() if current == "provenance" else real(run_id, outputs, current, restarts))
    run = investigate(("a.png", PNG))
    assert run["status"] == "failed" and "running" not in [s["status"] for s in run["trace"]]


def test_research_that_crashes_outside_a_claim_does_not_stay_busy(providers, fake_nlp, monkeypatch):  # noqa: F811
    run = submit(TOWER)
    real = pipeline._run_research
    monkeypatch.setattr(pipeline, "_run_research", crash)
    client.post(f"/api/claim-runs/{run['id']}/research")
    finish_research()
    assert client.get(f"/api/claim-runs/{run['id']}").json()["status"] == "failed"
    monkeypatch.setattr(pipeline, "_run_research", real)
    assert client.post(f"/api/claim-runs/{run['id']}/research").status_code == 202
    finish_research()


def test_a_restart_does_not_search_finished_claims_again(providers, fake_nlp):  # noqa: F811
    run = submit(BOTH)
    research_run(run)
    with SessionLocal() as db:
        stored = db.get(ClaimRun, run["id"])
        stored.status = "researching"
        db.delete(stored.claims[1].assessment)
        db.commit()
        kept = stored.claims[0].assessment.created_at
    calls = []
    providers["wikipedia"] = lambda query: calls.append(query) or []
    pipeline.resume_unfinished()
    finish_research()
    assert len(calls) == 1 and "Berlin" in calls[0]
    with SessionLocal() as db:
        assert db.get(ClaimAssessment, run["claims"][0]["id"]).created_at == kept


CHILD = """
import os, sys, time
from tests import conftest  # sets test storage, replaced below
os.environ["TRUTHLENS_STORAGE_DIR"] = sys.argv[1]
from app.agents import workflow
from app.main import app
from app.models.image import detector
from fastapi.testclient import TestClient
from tests.helpers import PNG
fine = {"verdict": "inconclusive", "probability": 0.5}
def die(image): os._exit(9)
detector.predict = die if sys.argv[2] == "die" else lambda image: fine
with TestClient(app) as client:
    if sys.argv[3] == "new":
        made = client.post("/api/investigations", files=[("files", ("a.png", PNG))]).json()
    client.post(f"/api/investigations/{client.get('/api/investigations').json()[0]['id']}/runs")
    for _ in range(200):
        runs = client.get("/api/runs").json()
        if runs and runs[0]["status"] != "running": break
        time.sleep(0.05)
    run = client.get(f"/api/runs/{runs[0]['id']}").json()
    print(len(runs), run["status"], [s["status"] for s in run["trace"]])
"""


def child(storage, mode, new="old"):
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    return subprocess.run([sys.executable, "-W", "ignore", "-c", CHILD, str(storage), mode, new], cwd=Path(__file__).parents[1], env=env, capture_output=True, text=True, timeout=120)


def test_a_killed_server_continues_after_a_restart(tmp_path):
    assert child(tmp_path, "die", "new").returncode == 9
    back = child(tmp_path, "work")
    assert back.stdout.strip() == "1 completed ['skipped', 'completed', 'skipped', 'completed', 'completed', 'completed']", back.stdout + back.stderr[-2000:]


def test_a_file_that_kills_every_server_is_left_out(tmp_path):
    assert [child(tmp_path, "die", new).returncode for new in ("new", "old")] == [9, 9]
    ended = child(tmp_path, "die")
    assert ended.returncode == 0 and ended.stdout.startswith("1 partial ['skipped', 'partial',"), ended.stdout + ended.stderr[-2000:]
