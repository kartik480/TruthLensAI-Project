"""Requests from other sites, abuse limits, hostile uploads, and what error answers give away."""

import logging
import shutil

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.api import runs
from app.core import security
from app.core.config import Settings, settings
from app.database.models import ClaimRun, Investigation, InvestigationRun
from app.database.session import SessionLocal, engine
from app.main import app
from app.services.claims import pipeline, research
from tests.helpers import PNG, finish_analysis, mp4

client = TestClient(app, raise_server_exceptions=False)
PAGE = "http://localhost:5173"
uploads = settings.storage_dir / "uploads"


def total():
    return client.get("/api/stats").json()["total"]


def create(**headers):
    return client.post("/api/investigations", data={"claim": "The tower opened in 1889."}, headers={k.replace("_", "-"): v for k, v in headers.items()})


# --- who may send requests ---


@pytest.mark.parametrize("headers", [
    {"origin": "https://evil.example"}, {"origin": "null"}, {"origin": "http://localhost:5173.evil.example"}, {"origin": "https://localhost:5173"},
    {"origin": "http://localhost:3000"}, {"sec_fetch_site": "cross-site"}, {"sec_fetch_site": "same-site"},
    {"origin": "https://evil.example", "sec_fetch_site": "same-origin"},
])
def test_other_sites_cannot_change_anything(headers):
    before = total()
    assert create(**headers).status_code == 403
    assert total() == before


@pytest.mark.parametrize("headers", [{"origin": PAGE}, {"origin": "http://127.0.0.1:5173", "sec_fetch_site": "same-origin"}, {}])
def test_the_page_and_local_scripts_can(headers):
    assert create(**headers).status_code == 201


@pytest.mark.parametrize("path", ["claims", "investigations/x/runs", "runs/x/cancel", "investigations/x/claim-runs", "claim-runs/x/research", "claim-runs/x/retry", "image-claim"])
def test_every_changing_route_is_guarded(path):
    assert client.post(f"/api/{path}", json={}, headers={"origin": "https://evil.example"}).status_code == 403
    assert client.post(f"/api/{path}", json={}, headers={"origin": PAGE}).status_code in (404, 422)


def test_no_route_changes_data_outside_post():
    methods = {m for operations in app.openapi()["paths"].values() for m in operations}
    assert methods == {"get", "post"}


def test_other_sites_cannot_read_answers():
    r = client.get("/api/investigations", headers={"origin": "https://evil.example"})
    assert not any(h.startswith("access-control") for h in r.headers)
    assert r.headers["cross-origin-resource-policy"] == "same-origin"
    assert client.options("/api/investigations", headers={"origin": "https://evil.example", "access-control-request-method": "POST"}).status_code == 403


@pytest.mark.parametrize("host, status", [("localhost:5173", 200), ("127.0.0.1:8010", 200), ("evil.example", 400), ("localhost.evil.example", 400)])
def test_only_known_host_names_are_answered(host, status):
    assert client.get("/api/investigations", headers={"host": host}).status_code == status


def test_default_settings_are_strict(monkeypatch):
    monkeypatch.delenv("TRUTHLENS_ALLOWED_HOSTS")
    monkeypatch.delenv("TRUTHLENS_MAX_POSTS_PER_MINUTE")
    default = Settings(_env_file=None)
    assert default.allowed_hosts == ["localhost", "127.0.0.1"] and default.max_posts_per_minute == 60
    assert "*" not in default.allowed_origins


# --- how much ---


def test_rate_limit(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(security.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(settings, "max_posts_per_minute", 2)
    security._recent.clear()
    try:
        create(origin="https://evil.example")  # a refused site must not use up the allowance
        assert [create().status_code for _ in range(3)] == [201, 201, 429]
        assert create().headers["retry-after"] == "60"
        assert client.get("/api/health").status_code == 200
        now[0] += 60
        assert create().status_code == 201
    finally:
        security._recent.clear()


def test_a_full_queue_refuses_new_work(monkeypatch, fake_media):
    created = create().json()
    monkeypatch.setattr(settings, "max_queued", 0)
    before = total()
    assert client.post("/api/investigations", files=[("files", ("a.png", PNG))]).status_code == 429
    assert client.post(f"/api/investigations/{created['id']}/runs").status_code == 429
    run = client.post(f"/api/investigations/{created['id']}/claim-runs").json()
    assert client.post(f"/api/claim-runs/{run['id']}/research").status_code == 429
    assert client.post(f"/api/claim-runs/{run['id']}/retry").status_code == 429
    assert total() == before


def test_queue_counts_only_unfinished_work():
    with SessionLocal() as db:
        security.ensure_room(db, InvestigationRun.id, InvestigationRun.status == "nothing has this status")
        security.ensure_room(db, ClaimRun.id, ClaimRun.status == "nothing has this status")


def test_comparisons_are_limited_and_always_released(monkeypatch, fake_media):
    post = lambda data: client.post("/api/image-claim", data={"claim": "A tower"}, files={"file": ("a.png", data)}).status_code  # noqa: E731
    assert [post(b"not an image") for _ in range(5)] == [415] * 5  # failures give their place back
    assert post(PNG) == 200
    for _ in range(4):
        assert runs._comparisons.acquire(blocking=False)
    try:
        assert post(PNG) == 429
    finally:
        runs._comparisons.release(4)


def test_only_uploads_may_be_large():
    assert client.post("/api/claims", json={"text": "a", "padding": "x" * 1_100_000}).status_code == 413
    chunked = client.post("/api/claims", content=iter([b"{}"]), headers={"content-type": "application/json"})
    assert chunked.status_code == 411


def test_low_disk_space_refuses_files_but_not_claims(monkeypatch):
    monkeypatch.setattr(settings, "min_free_disk_mb", shutil.disk_usage(settings.storage_dir).total // 1024**2 + 1)
    assert client.post("/api/investigations", files=[("files", ("a.png", PNG))]).status_code == 507
    assert create().status_code == 201


# --- hostile files and paths ---


@pytest.mark.parametrize("name", ["../../evil.png", "..\\..\\evil.png", "C:\\Windows\\evil.png", "/etc/passwd", "a.png:stream", "CON", "x\u202egnp.exe", "%2e%2e%2fevil.png"])
def test_file_names_never_reach_the_disk(name, fake_media):
    body = client.post("/api/investigations", files=[("files", (name, PNG))]).json()
    finish_analysis()
    [item] = body["evidence"]
    assert "/" not in item["filename"] and "\\" not in item["filename"]
    assert [p.name for p in (uploads / body["id"]).iterdir()] == [f"{item['id']}.png"]


@pytest.mark.parametrize("data", [b"<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script></svg>", b"<html><script>1</script>", b"MZ\x90", b"#EXTM3U\nfile:///etc/passwd", b"PK\x03\x04", b""])
def test_active_or_unknown_content_is_refused(data):
    assert client.post("/api/investigations", files=[("files", ("photo.png", data, "image/png"))]).status_code == 415


def test_huge_video_frames_are_refused(monkeypatch):
    monkeypatch.setattr(settings, "max_video_megapixels", 0.05)  # the sample is 320 x 240
    r = client.post("/api/investigations", files=[("files", ("a.mp4", mp4()))])
    assert r.status_code == 413 and "megapixels" in r.json()["detail"]


@pytest.mark.parametrize("path", [
    "evidence/..%2f..%2f..%2fbackend%2f.env/image", "evidence/%2e%2e%5c%2e%2e%5c.env/image", "evidence/x/frames/..%2f1", "runs/..%2f..%2f.env/report.html",
    "investigations/' OR 1=1--", "runs/x", "claim-runs/x", "claim-runs/x/evidence", "claim-runs/x/assessment", "evidence/x/frames/-1",
])
def test_guessed_and_traversal_paths_give_nothing(path):
    r = client.get(f"/api/{path}")
    assert r.status_code in (404, 422)
    assert "TRUTHLENS_" not in r.text and str(settings.storage_dir) not in r.text


def test_images_are_served_only_as_images(fake_media):
    body = client.post("/api/investigations", files=[("files", ("a.html", PNG, "text/html"))]).json()
    finish_analysis()
    r = client.get(f"/api/evidence/{body['evidence'][0]['id']}/image")
    assert (r.headers["content-type"], r.headers["x-content-type-options"], r.headers["x-frame-options"]) == ("image/png", "nosniff", "DENY")


# --- error answers and secrets ---


@pytest.mark.parametrize("body", [b'{"text":"The tower \\ud800 opened."}', b"{", b"[]", b'{"text":5}', b'{"text":"   "}', b'{"text":null}'])
def test_bad_input_is_refused_without_repeating_it(body):
    r = client.post("/api/claims", content=body, headers={"content-type": "application/json"})
    assert r.status_code == 422
    assert all(e["msg"] and set(e) == {"type", "loc", "msg"} for e in r.json()["detail"])


def test_unexpected_errors_show_no_details(monkeypatch):
    def fail(*_):
        raise RuntimeError(f"private {settings.storage_dir}")

    monkeypatch.setattr(pipeline, "create_run", fail)
    r = client.post("/api/claims", json={"text": "The tower opened."})
    assert (r.status_code, r.text) == (500, "Internal Server Error")


def test_keys_never_appear_in_answers_or_logs(monkeypatch, caplog, fake_nlp):
    key = "not-a-real-key-4711"
    for name in ("tavily_api_key", "google_factcheck_api_key"):
        monkeypatch.setattr(settings, name, SecretStr(key))

    def fail(query):
        raise ValueError(f"provider failed for {settings.tavily_api_key}")

    monkeypatch.setattr(research, "PROVIDERS", dict.fromkeys(research.PROVIDERS, fail))
    with caplog.at_level(logging.DEBUG):
        run = client.post("/api/claims", json={"text": "The tower opened in 1889."}).json()
        client.post(f"/api/claim-runs/{run['id']}/research")
        pipeline.wait(60)
    pages = [client.get(p).text for p in ("/api/health", f"/api/claim-runs/{run['id']}", f"/api/claim-runs/{run['id']}/assessment", "/openapi.json", "/api/models/text")]
    assert "error" in pages[2] and key not in "".join(pages) + caplog.text + repr(settings)


def test_database_errors_do_not_log_claim_text():
    assert engine.hide_parameters
    with SessionLocal() as db, pytest.raises(Exception) as failed:
        db.add_all([Investigation(id="same", claim="PRIVATE TEXT"), Investigation(id="same", claim="PRIVATE TEXT")])
        db.commit()
    assert "PRIVATE TEXT" not in str(failed.value)
