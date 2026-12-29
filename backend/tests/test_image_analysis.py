import json
import threading

import pytest
import torch
from fastapi.testclient import TestClient
from huggingface_hub import try_to_load_from_cache
from PIL import Image

from app.core.config import settings
from app.database.models import Investigation
from app.database.session import SessionLocal
from app.main import app
from app.models.image import detector, forensics
from app.services import analysis
from app.services.uploads import evidence_path
from tests.helpers import PNG, encode, finish_analysis, photo, wav

client = TestClient(app)


def upload(*files, claim=""):
    return client.post("/api/investigations", data={"claim": claim}, files=[("files", f) for f in files])


def fetch(investigation_id):
    return client.get(f"/api/investigations/{investigation_id}").json()


@pytest.mark.parametrize("fmt, ext", [("PNG", "png"), ("JPEG", "jpg"), ("WEBP", "webp")])
def test_valid_image_is_analyzed_and_stored(fake_detector, fmt, ext):
    flagged = client.get("/api/stats").json()["images_flagged"]
    data = encode(photo(), fmt)
    created = upload((f"a.{ext}", data)).json()
    finish_analysis()
    body = fetch(created["id"])
    assert body["status"] == "completed"
    [item] = body["evidence"]
    findings = item["analysis"]["findings"]
    assert item["analysis"]["error"] is None
    assert findings["detector"] == fake_detector
    assert findings["integrity"]["hash_matches"] is True
    assert (findings["integrity"]["width"], findings["integrity"]["height"]) == (640, 480)
    assert findings["forensics"]["available"] is True
    assert client.get("/api/stats").json()["images_flagged"] == flagged + 1

    image = client.get(f"/api/evidence/{item['id']}/image")
    assert image.content == data
    assert image.headers["content-type"] == f"image/{ext.replace('jpg', 'jpeg')}"


def test_status_transitions(monkeypatch, fake_detector):
    started, release = threading.Event(), threading.Event()

    def slow(image):
        started.set()
        assert release.wait(20)
        return fake_detector

    monkeypatch.setattr(detector, "predict", slow)
    created = upload(("a.png", PNG)).json()
    assert created["status"] == "pending"
    assert started.wait(20)
    assert fetch(created["id"])["status"] == "processing"
    release.set()
    finish_analysis()
    assert fetch(created["id"])["status"] == "completed"


def test_inference_error_marks_failed_but_keeps_other_findings(monkeypatch, fake_detector):
    def predict(image):
        if image.size == (96, 96):
            raise RuntimeError("secret internal path")
        return fake_detector

    monkeypatch.setattr(detector, "predict", predict)
    created = upload(("bad.png", PNG), ("good.png", encode(photo()))).json()
    finish_analysis()
    body = fetch(created["id"])
    assert body["status"] == "failed"
    by_name = {e["filename"]: e["analysis"] for e in body["evidence"]}
    assert by_name["bad.png"]["findings"] is None
    assert "RuntimeError" in by_name["bad.png"]["error"]
    assert "secret" not in by_name["bad.png"]["error"]
    assert by_name["good.png"]["findings"]


def test_damaged_and_oversized_images_are_refused(monkeypatch):
    jpeg = encode(photo(), "JPEG")
    assert upload(("cut.jpg", jpeg[: len(jpeg) // 2])).status_code == 422
    assert upload(("header.png", PNG[:40])).status_code == 422
    assert upload(("fake.jpg", b"%PDF-1.7 not an image")).status_code == 415
    monkeypatch.setattr(settings, "max_image_megapixels", 0)
    assert upload(("big.png", PNG)).status_code == 413


def test_claim_only_stays_pending():
    created = upload(claim="No image here").json()
    finish_analysis()
    assert fetch(created["id"])["status"] == "pending"


def test_restart_resumes_unfinished(fake_detector):
    created = upload(("a.png", PNG)).json()
    finish_analysis()
    with SessionLocal() as db:
        investigation = db.get(Investigation, created["id"])
        db.delete(investigation.evidence[0].analysis)
        investigation.status = "processing"
        db.commit()
    analysis.resume_unfinished()
    finish_analysis()
    body = fetch(created["id"])
    assert body["status"] == "completed"
    assert body["evidence"][0]["analysis"]["findings"]


def test_file_changed_on_disk_is_reported(fake_detector):
    created = upload(("a.png", PNG)).json()
    finish_analysis()
    with SessionLocal() as db:
        evidence = db.get(Investigation, created["id"]).evidence[0]
        evidence_path(evidence).write_bytes(encode(photo(96, 96, seed=1)))
        assert analysis.analyze_image(evidence)["integrity"]["hash_matches"] is False


def test_image_endpoint_only_serves_images(fake_media):
    created = upload(("a.wav", wav())).json()
    finish_analysis()
    assert client.get(f"/api/evidence/{created['evidence'][0]['id']}/image").status_code == 404
    assert client.get("/api/evidence/nope/image").status_code == 404


def notes(section):
    return " ".join(n["text"] for n in section["notes"] if n["level"] == "notable")


def reopen(data):
    import io

    return Image.open(io.BytesIO(data))


def test_metadata():
    plain = encode(photo(96, 96), "JPEG")
    result = forensics.read_metadata(reopen(plain), plain)
    assert result["exif"] == {} and notes(result) == ""  # missing metadata is never suspicious

    exif = Image.Exif()
    exif[0x0110], exif[0x0131] = "Pixel 9", "Adobe Photoshop 26"
    data = encode(photo(96, 96), "JPEG", exif=exif)
    result = forensics.read_metadata(reopen(data), data)
    assert result["exif"]["Model"] == "Pixel 9"
    assert "photoshop" in notes(result)


def test_integrity():
    for quality in (50, 75, 92):
        data = encode(photo(), "JPEG", quality=quality)
        result = forensics.check_integrity(reopen(data), data, "jpg", True)
        assert abs(result["jpeg_quality"] - quality) <= 2
        assert result["trailing_bytes"] == 0
    for fmt, ext in (("PNG", "png"), ("WEBP", "webp"), ("JPEG", "jpg")):
        data = encode(photo(), fmt) + b"hidden payload" * 10
        assert forensics.check_integrity(reopen(data), data, ext, True)["trailing_bytes"] == 140


def test_forensics_flags_spliced_region_and_not_a_clean_photo():
    clean = photo()
    assert notes(forensics.analyze_forensics(clean, "png")) == ""
    spliced = clean.copy()
    spliced.paste(photo(seed=1).resize((160, 120)).resize((80, 60)).resize((160, 120)), (240, 180))
    result = forensics.analyze_forensics(spliced, "png")
    cells = result["noise"]["cells"]
    assert result["noise"]["outliers"] > 0
    assert max(max(row) for row in cells) == max(cells[r][c] for r in range(6, 10) for c in range(6, 10))

    jpeg = reopen(encode(clean, "JPEG", quality=40)).convert("RGB").crop((3, 0, 640, 480))
    result = forensics.analyze_forensics(jpeg, "png")
    assert result["block_grid_strength"] > 1.15 and result["block_grid_offset"] == 5
    assert forensics.analyze_forensics(Image.new("RGB", (32, 32)), "png")["available"] is False
    flat = forensics.analyze_forensics(Image.new("RGB", (300, 300)), "png")
    json.dumps(flat, allow_nan=False)  # flat images must not produce infinities
    assert notes(flat) == ""


def test_verdict_bands():
    low, high = detector.CARD["low"], detector.CARD["high"]
    assert 0 < low <= high < 1
    assert detector.verdict(high) == "likely_ai"
    assert detector.verdict(low - 0.001) == "likely_not_ai"
    if low < high:
        assert detector.verdict((low + high) / 2) == "inconclusive"


@pytest.mark.parametrize("image", [Image.new("RGB", (500, 500), "red"), Image.new("RGB", (1, 1)), photo(100, 400)])
def test_blank_or_tiny_images_get_no_score(image):
    result = detector.predict(image)
    assert (result["verdict"], result["probability"]) == ("not_scored", None)


def test_gpu_failure_falls_back_to_cpu(monkeypatch):
    class Model(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.weight = torch.nn.Parameter(torch.zeros(1, device="meta"))
            self.on_cpu = False

        def to(self, device):
            self.on_cpu = device == "cpu"
            return self

        def forward(self, x):
            if not self.on_cpu:
                raise torch.OutOfMemoryError("CUDA out of memory")
            return torch.tensor([[1.5]])

    model = Model()
    monkeypatch.setattr(detector, "_model", model)
    assert detector._logit(torch.zeros(1)) == (1.5, "cpu")


weights = try_to_load_from_cache(detector.REPO, "model.safetensors", revision=detector.REVISION)


@pytest.mark.skipif(not isinstance(weights, str), reason="model weights not downloaded")
def test_real_model_runs_end_to_end():
    created = upload(("a.png", encode(photo())), ("b.jpg", encode(photo(seed=2), "JPEG"))).json()
    finish_analysis()
    body = fetch(created["id"])
    assert body["status"] == "completed"
    results = [e["analysis"]["findings"]["detector"] for e in body["evidence"]]
    assert all(0 <= r["probability"] <= 1 and r["revision"] == detector.REVISION for r in results)
    assert results[0]["raw_logit"] != results[1]["raw_logit"]
    image = photo()
    assert detector.predict(image)["raw_logit"] == detector.predict(image)["raw_logit"]
