import hashlib

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app
from app.services.uploads import sniff
from tests.helpers import PNG, finish_analysis

client = TestClient(app)
pytestmark = pytest.mark.usefixtures("fake_detector")
uploads = settings.storage_dir / "uploads"


def stored():
    return {p for p in uploads.rglob("*")}


def test_health():
    assert client.get("/api/health").json()["status"] == "ok"


def test_upload_roundtrip_and_stats():
    before = client.get("/api/stats").json()
    r = client.post(
        "/api/investigations",
        data={"claim": " The bridge fell in 2019 "},
        files=[("files", ("../../evil.exe", PNG, "text/plain"))],
    )
    assert r.status_code == 201
    body = r.json()
    [item] = body["evidence"]
    assert body["claim"] == "The bridge fell in 2019"
    assert body["status"] == "pending"
    assert (item["kind"], item["filename"]) == ("image", "evil.exe")
    assert item["sha256"] == hashlib.sha256(PNG).hexdigest()
    assert (uploads / body["id"] / f"{item['id']}.png").read_bytes() == PNG

    finish_analysis()
    fetched = client.get(f"/api/investigations/{body['id']}").json()
    assert (fetched["id"], fetched["claim"]) == (body["id"], body["claim"])
    assert fetched["evidence"][0].items() >= item.items()
    assert fetched["created_at"].endswith("Z")
    assert client.get("/api/investigations").json()[0]["id"] == body["id"]
    after = client.get("/api/stats").json()
    assert after["total"] == before["total"] + 1
    assert after["evidence_by_kind"]["image"] == before["evidence_by_kind"]["image"] + 1


def test_rejections_leave_nothing_behind(monkeypatch):
    before, total = stored(), client.get("/api/stats").json()["total"]
    post = lambda **kw: client.post("/api/investigations", **kw).status_code
    good = ("files", ("a.png", PNG))
    assert post(data={"claim": "  "}) == 422
    assert post(data={"claim": "x" * (settings.max_claim_chars + 1)}) == 422
    assert post(files=[good] * (settings.max_files + 1)) == 422
    assert post(files=[good, ("files", ("fake.png", b"MZ not an image"))]) == 415
    monkeypatch.setitem(settings.max_file_mb, "image", 0)
    assert post(files=[good]) == 413
    monkeypatch.setattr(settings, "max_request_mb", 0)
    assert post(files=[good]) == 413
    assert stored() == before
    assert client.get("/api/stats").json()["total"] == total


def test_unknown_investigation():
    assert client.get("/api/investigations/nope").status_code == 404


@pytest.mark.parametrize(
    "head, expected",
    [
        (b"\xff\xd8\xff\xe0", ("image", "jpg")),
        (b"RIFF\0\0\0\0WEBP", ("image", "webp")),
        (b"RIFF\0\0\0\0WAVE", ("audio", "wav")),
        (b"\0\0\0\x18ftypisom", ("video", "mp4")),
        (b"\0\0\0\x18ftypM4A ", ("audio", "m4a")),
        (b"\0\0\0\x18ftypheic", None),
        (b"\xff\xfb\x90\x00", ("audio", "mp3")),
        (b"\xff\xfe\x00\x00", None),  # UTF-16 text, not MP3
        (b"", None),
    ],
)
def test_sniff(head, expected):
    assert sniff(head) == expected
