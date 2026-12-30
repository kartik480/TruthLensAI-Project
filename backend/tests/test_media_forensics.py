"""M15: Content Credentials, experimental video checks, and unusual but valid media. Models are faked; the credentials library is real."""

import datetime
import io
import socket
import sys
from pathlib import Path

import av
import c2pa
import numpy as np
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app
from app.models.audio import speech
from app.models.image import detector
from app.models.video import temporal
from app.services import credentials
from tests.helpers import PNG, encode, finish_analysis, mp4, photo, wav

client = TestClient(app)
AI = "http://cv.iptc.org/newscodes/digitalsourcetype/trainedAlgorithmicMedia"


def upload(name, data):
    return client.post("/api/investigations", files=[("files", (name, data))])


def analyzed(name, data) -> dict:
    created = upload(name, data).json()
    finish_analysis()
    return client.get(f"/api/investigations/{created['id']}").json()["evidence"][0]


# --- Content Credentials ----------------------------------------------------------------------------------------------


class Signer:
    """A signing certificate made for the test, under a root that no real trust list has."""

    def __init__(self):
        root_key, self.key = ec.generate_private_key(ec.SECP256R1()), ec.generate_private_key(ec.SECP256R1())
        self.root = self._certificate("Test Root", root_key, "Test Root", root_key, True)
        self.chain = self._certificate("Test Signer", self.key, "Test Root", root_key, False) + self.root

    @staticmethod
    def _certificate(name, key, issuer, issuer_key, is_root) -> bytes:
        full = lambda cn: x509.Name([x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Test Org"), x509.NameAttribute(NameOID.COMMON_NAME, cn)])  # noqa: E731
        now = datetime.datetime.now(datetime.timezone.utc)
        builder = (
            x509.CertificateBuilder().subject_name(full(name)).issuer_name(full(issuer)).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - datetime.timedelta(1)).not_valid_after(now + datetime.timedelta(1))
            .add_extension(x509.BasicConstraints(is_root, None), True)
            .add_extension(x509.KeyUsage(not is_root, False, False, False, False, is_root, is_root, False, False), True)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(issuer_key.public_key()), False)
        )
        if not is_root:
            builder = builder.add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.EMAIL_PROTECTION]), False)
        return builder.sign(issuer_key, hashes.SHA256()).public_bytes(serialization.Encoding.PEM)

    def sign(self, data: bytes, mime: str, remote: str | None = None) -> bytes:
        private = self.key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
        actions = [{"action": "c2pa.created", "digitalSourceType": AI}, {"action": "c2pa.edited"}]
        manifest = {"claim_generator_info": [{"name": "Test Camera", "version": "1"}], "assertions": [{"label": "c2pa.actions.v2", "data": {"actions": actions}}]}
        out = io.BytesIO()
        with c2pa.Signer.from_info(c2pa.C2paSignerInfo(b"es256", self.chain, private, None)) as signer, c2pa.Builder(manifest) as builder:
            if remote:
                builder.set_no_embed()
                builder.set_remote_url(remote)
            builder.sign(signer, mime, io.BytesIO(data), out)
        return out.getvalue()


@pytest.fixture(scope="module")
def signer():
    return Signer()


@pytest.fixture
def trusted(signer, tmp_path, monkeypatch):
    """Puts the test root on the trust list."""
    for name in ("signers", "timestamps"):
        (tmp_path / f"{name}.pem").write_bytes(signer.root)
    monkeypatch.setattr(credentials, "LISTS", tmp_path)
    credentials._context.cache_clear()
    yield signer
    credentials._context.cache_clear()


def read(tmp_path, data, name="file.jpg"):
    path = tmp_path / name
    path.write_bytes(data)
    found = credentials.read(path)
    path.unlink()  # fails on Windows if the check left the file open
    return found


JPEG = encode(photo(), "JPEG", quality=90)
KINDS = [(JPEG, "image/jpeg", "a.jpg"), (encode(photo()), "image/png", "a.png"), (encode(photo(), "WEBP"), "image/webp", "a.webp"),
         (wav(), "audio/wav", "a.wav"), (mp4(sound=True), "video/mp4", "a.mp4")]


@pytest.mark.parametrize("data, mime, name", KINDS, ids=[k[2] for k in KINDS])
def test_valid_credentials(trusted, tmp_path, data, mime, name):
    found = read(tmp_path, trusted.sign(data, mime), name)
    assert (found["status"], found["signer"], found["tool"]) == ("valid", "Test Org", "Test Camera")
    assert found["actions"] == ["c2pa.created", "c2pa.edited"] and found["declares_ai"] and found["problems"] == []


def test_unknown_signer_is_not_called_valid(signer, tmp_path):
    found = read(tmp_path, signer.sign(JPEG, "image/jpeg"))
    assert (found["status"], found["problems"]) == ("unverifiable", ["signingCredential.untrusted"])


def test_changed_file_and_changed_credentials_are_invalid(trusted, tmp_path):
    signed = trusted.sign(JPEG, "image/jpeg")
    for position in (len(signed) - 2000, signed.find(b"Test Camera")):
        changed = bytearray(signed)
        changed[position] ^= 1
        assert read(tmp_path, bytes(changed))["status"] == "invalid"


def test_missing_unsupported_and_damaged(trusted, tmp_path):
    assert read(tmp_path, JPEG)["status"] == "missing"
    assert read(tmp_path, b"\x1aE\xdf\xa3" + b"\0" * 500, "a.webm")["status"] == "unsupported"
    assert read(tmp_path, b"OggS" + b"\0" * 500, "a.ogg")["status"] == "unsupported"
    signed = trusted.sign(JPEG, "image/jpeg")
    start = signed.find(b"jumb")
    damaged = signed[: start + 30] + b"\xff" * 270 + signed[start + 300 :]
    assert read(tmp_path, damaged)["status"] == "unverifiable"
    for end in range(start, start + 4000, 400):  # cut off inside the credentials
        assert read(tmp_path, signed[:end])["status"] != "valid"


def test_a_file_cannot_make_the_app_contact_an_address(signer, tmp_path):
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        server.listen()
        server.settimeout(0.5)
        found = read(tmp_path, signer.sign(JPEG, "image/jpeg", remote=f"http://127.0.0.1:{server.getsockname()[1]}/x.c2pa"))
        with pytest.raises(TimeoutError):
            server.accept()
    assert found["status"] == "unverifiable" and "does not fetch" in found["reason"]


def test_shipped_trust_lists_load():
    credentials._context.cache_clear()
    assert credentials._context().is_valid
    assert all((credentials.LISTS / f"{n}.pem").read_text(encoding="utf-8").count("BEGIN CERTIFICATE") > 10 for n in ("signers", "timestamps"))


def test_credentials_are_saved_and_never_change_the_verdict(fake_media, signer):
    plain, signed = analyzed("a.jpg", JPEG)["analysis"]["findings"], analyzed("a.jpg", signer.sign(JPEG, "image/jpeg"))["analysis"]["findings"]
    assert (plain["credentials"]["status"], signed["credentials"]["status"]) == ("missing", "unverifiable")
    assert plain["detector"] == signed["detector"]
    assert "says nothing about whether the file is genuine" in plain["credentials"]["reason"]
    for name, data in (("a.wav", wav()), ("a.mp4", mp4())):
        assert analyzed(name, data)["analysis"]["findings"]["credentials"]["status"] == "missing"


def test_failed_credentials_check_keeps_the_other_findings(fake_media, monkeypatch):
    def broken():
        raise OSError("trust list missing")

    monkeypatch.setattr(credentials, "_context", broken)
    found = analyzed("a.wav", wav())["analysis"]["findings"]
    assert found["credentials"]["status"] == "unverifiable" and found["detector"]["verdict"] == "inconclusive"


def test_report_page_shows_credentials(fake_media):
    created = upload("a.jpg", JPEG).json()
    finish_analysis()
    run = client.post(f"/api/investigations/{created['id']}/runs").json()
    from app.agents import workflow

    workflow._worker.submit(lambda: None).result(timeout=120)
    assert client.get(f"/api/runs/{run['id']}").json()["report"]["media"][0]["credentials"]["status"] == "missing"
    assert "Content Credentials: <b>none in this file</b>" in client.get(f"/api/runs/{run['id']}/report.html").text


# --- video over time --------------------------------------------------------------------------------------------------


def clip(path: Path, scenes: list[tuple[int, int]], rate=24, sound_seconds=0.0) -> Path:
    """scenes: (picture number, frames). Each picture is large blobs, with slight changes from frame to frame."""
    with av.open(str(path), "w", format="mp4") as out:
        stream = out.add_stream("mpeg4", rate=rate, bit_rate=4_000_000)
        stream.width, stream.height, stream.pix_fmt = 320, 240, "yuv420p"
        track = out.add_stream("aac", rate=16000) if sound_seconds else None
        for number, frames in scenes:
            blobs = np.kron(np.random.default_rng(number).integers(0, 230, (6, 8, 3)), np.ones((40, 40, 1)))
            for i in range(frames):
                out.mux(stream.encode(av.VideoFrame.from_ndarray((blobs + i % 3).astype(np.uint8), format="rgb24")))
        out.mux(stream.encode())
        if track:
            tone = (np.sin(np.arange(int(16000 * sound_seconds)) / 10) * 0.3).astype(np.float32)[None]
            frame = av.AudioFrame.from_ndarray(tone, format="fltp", layout="mono")
            frame.sample_rate = 16000
            out.mux(track.encode(frame))
            out.mux(track.encode())
    return path


def rows(path):
    return {c["key"]: c for c in temporal.analyze(path)["checks"]}


@pytest.mark.parametrize("rate", [5, 24, 60])
def test_scene_changes_at_different_frame_rates(tmp_path, rate):
    found = rows(clip(tmp_path / "a.mp4", [(1, rate), (2, rate), (3, rate)], rate))
    assert found["scene_changes"]["times"] == pytest.approx([1, 2], abs=0.02)
    assert found["brief_flashes"]["times"] == [] and found["scene_changes"]["status"] == "experimental"


def test_steady_video_and_inserted_frame(tmp_path):
    assert rows(clip(tmp_path / "a.mp4", [(1, 48)]))["scene_changes"]["times"] == []
    assert rows(clip(tmp_path / "b.mp4", [(1, 24), (2, 1), (1, 24)]))["brief_flashes"]["times"] == pytest.approx([1], abs=0.05)


def test_track_timing_and_missing_sound(tmp_path):
    found = rows(clip(tmp_path / "a.mp4", [(1, 48)], sound_seconds=3))["track_timing"]
    assert found["status"] == "experimental" and "differ by +1.0" in found["result"]
    found = rows(clip(tmp_path / "b.mp4", [(1, 48)]))
    assert found["track_timing"]["status"] == "unavailable"
    assert {found[k]["status"] for k in ("lip_sync", "face_consistency")} == {"unavailable"}


def test_scan_limits_and_failures(tmp_path, monkeypatch):
    path = clip(tmp_path / "a.mp4", [(1, 48)])
    monkeypatch.setattr(temporal, "MAX_FRAMES", 10)
    found = temporal.analyze(path)
    assert found["frames_examined"] == 10 and not found["whole_video"]
    monkeypatch.setattr(temporal, "CHECKS", (("x", "X", lambda s: 1 / 0, ""),))
    assert temporal.analyze(path)["checks"][0]["status"] == "failed"
    path.write_bytes(b"not a video")
    assert temporal.analyze(path)["checks"][0]["status"] == "failed"
    path.unlink()


def test_experiments_are_saved_apart_from_the_video_verdict(fake_media):
    found = analyzed("a.mp4", mp4())["analysis"]["findings"]
    assert found["temporal"]["version"] == temporal.VERSION and found["temporal"]["frames_examined"] == 16
    assert "temporal" not in str(found["summary"])


# --- unusual but valid files, refusals and failures -------------------------------------------------------------------


@pytest.mark.parametrize("size", [(4000, 130), (130, 3000), (385, 383), (2048, 2048)])
def test_every_image_shape_reaches_the_model_at_the_same_size(monkeypatch, size):
    shapes = []
    monkeypatch.setattr(detector, "_logit", lambda x: shapes.append(tuple(x.shape)) or (0.0, "test"))
    assert detector.predict(photo(*size))["probability"] is not None
    assert shapes == [(1, 3, 384, 384)]


@pytest.mark.parametrize("rate", [8000, 16000, 44100, 48000])
def test_sample_rates_give_the_same_sound(fake_media, tmp_path, rate):
    path = tmp_path / "a.wav"
    path.write_bytes(wav(rate=rate))
    samples, native = speech.decode(path)
    assert native == rate and len(samples) == pytest.approx(3 * speech.RATE, abs=200)
    spectrum = np.abs(np.fft.rfft(samples))
    assert np.fft.rfftfreq(len(samples), 1 / speech.RATE)[spectrum.argmax()] == pytest.approx(220, abs=2)


def test_short_and_long_recordings(fake_media, tmp_path):
    path = tmp_path / "a.wav"
    path.write_bytes(wav(0.4))
    assert speech.analyze(path)["detector"]["verdict"] == "not_scored"
    path.write_bytes(wav(speech.MAX_SECONDS + 30, rate=8000))
    found = speech.analyze(path)
    assert found["features"]["duration_seconds"] == speech.MAX_SECONDS and len(found["detector"]["windows"]) == speech.MAX_WINDOWS
    path.unlink()


@pytest.mark.parametrize("name, data", [("a.gif", encode(photo(96, 96).convert("P"), "GIF")), ("a.bmp", encode(photo(96, 96), "BMP")), ("a.jpg", b"plain text"), ("a.mid", b"MThd" + b"\0" * 20)])
def test_unsupported_formats(name, data):
    assert upload(name, data).status_code == 415


def test_oversized_media(monkeypatch):
    monkeypatch.setattr(settings, "max_file_mb", {"image": 0, "audio": 0, "video": 0})
    for name, data in (("a.png", PNG), ("a.wav", wav()), ("a.mp4", mp4())):
        assert upload(name, data).status_code == 413


def test_voice_model_that_cannot_load(fake_media, monkeypatch):
    def broken(window):
        raise OSError("weights missing")

    monkeypatch.setattr(speech, "score", broken)
    alone, video = analyzed("a.wav", wav()), analyzed("a.mp4", mp4(sound=True))
    assert alone["analysis"]["findings"] is None and "OSError" in alone["analysis"]["error"]
    found = video["analysis"]["findings"]
    assert found["audio_track"] is None and found["audio_error"] and found["frames"] and found["credentials"]["status"] == "missing"


def test_analysis_leaves_no_marker_or_open_file(fake_media):
    item = analyzed("a.mp4", mp4(sound=True))
    [path] = settings.storage_dir.glob(f"uploads/*/{item['id']}.mp4")
    assert not path.with_suffix(".tries").exists()
    path.rename(path.with_suffix(".moved"))  # fails on Windows while a decoder holds the file


def test_evaluation_framework():
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "research/experiments"))
    try:
        import media_eval

        media_eval.self_test()
    finally:
        sys.path.pop(0)
