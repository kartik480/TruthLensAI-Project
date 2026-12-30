import os
import tempfile

# Must be set before app modules are imported, so tests never touch real storage.
os.environ["TRUTHLENS_STORAGE_DIR"] = tempfile.mkdtemp(prefix="truthlens-test-")
os.environ["TRUTHLENS_DATABASE_URL"] = ""
# The test client calls itself "testserver" and sends far more requests than a person; test_security.py checks the real limits.
os.environ["TRUTHLENS_ALLOWED_HOSTS"] = '["localhost", "127.0.0.1", "testserver"]'
os.environ["TRUTHLENS_MAX_POSTS_PER_MINUTE"] = "100000"
# Keys in backend/.env must not leak into tests; each test turns on the providers it fakes.
os.environ["TRUTHLENS_TAVILY_API_KEY"] = ""
os.environ["TRUTHLENS_GOOGLE_FACTCHECK_API_KEY"] = ""
os.environ["TRUTHLENS_RESEARCH_PROVIDERS"] = '["wikipedia", "web", "fact_check"]'

import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def no_retry_wait(monkeypatch):
    from app.agents import workflow

    monkeypatch.setattr(workflow, "RETRY_WAIT_S", 0)


@pytest.fixture
def fake_detector(monkeypatch):
    """Replaces only the network; tests using it check the workflow, not the model."""
    from app.models.image import detector

    result = {"verdict": "likely_ai", "probability": 0.97, "raw_logit": 4.0, "device": "test", "seconds": 0.0, "model": "fake", "revision": "0"}
    monkeypatch.setattr(detector, "predict", lambda image: result)
    return result


@pytest.fixture
def fake_nlp(monkeypatch):
    """Word-overlap embeddings and scripted stance, so tests need no model download.

    Returns a dict: passage substring -> NLI probabilities for passages containing it (default neutral).
    """
    import zlib

    import numpy as np

    from app.models.text import nlp

    stance = {}

    def embed(texts):
        vectors = np.zeros((len(texts), 512))
        for row, text in enumerate(texts):
            for word in text.lower().split():
                word = word.strip(".,;:!?\"'()")
                if len(word) > 2:
                    vectors[row, zlib.crc32(word.encode()) % 512] += 1
        return vectors / np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-9)

    def nli(pairs):
        neutral = {"entailment": 0.1, "neutral": 0.8, "contradiction": 0.1}
        return [next((v for k, v in stance.items() if k in premise), neutral) for premise, _ in pairs]

    monkeypatch.setattr(nlp, "embed", embed)
    monkeypatch.setattr(nlp, "nli", nli)
    return stance


@pytest.fixture
def fake_media(monkeypatch, fake_detector):
    """Replaces every media network. Set similarity or voice in the returned dict to script them."""
    import numpy as np

    from app.models.audio import speech
    from app.models.image import understanding
    from app.models.video import frames

    script = {"similarity": 0.2, "voice": 0.2}
    monkeypatch.setattr(understanding, "similarities", lambda images, texts: np.full((len(images), len(texts)), script["similarity"]))
    monkeypatch.setattr(speech, "score", lambda window: script["voice"])
    monkeypatch.setattr(frames, "_count_faces", lambda frame: [])
    return script
