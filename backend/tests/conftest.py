import os
import tempfile

# Must be set before app modules are imported, so tests never touch real storage.
os.environ["TRUTHLENS_STORAGE_DIR"] = tempfile.mkdtemp(prefix="truthlens-test-")
os.environ["TRUTHLENS_DATABASE_URL"] = ""

import pytest  # noqa: E402


@pytest.fixture
def fake_detector(monkeypatch):
    """Replaces only the network; tests using it check the workflow, not the model."""
    from app.models.image import detector

    result = {"verdict": "likely_ai", "probability": 0.97, "raw_logit": 4.0, "device": "test", "seconds": 0.0, "model": "fake", "revision": "0"}
    monkeypatch.setattr(detector, "predict", lambda image: result)
    return result
