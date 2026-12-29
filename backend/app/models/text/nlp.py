"""Local NLP models for claims. All run on the CPU so they never compete with the image detector for VRAM.

- spaCy en_core_web_sm: sentences, part of speech and named entities (12 MB, installed as a package).
- all-MiniLM-L6-v2: passage relevance and near-duplicate detection (91 MB, Apache-2.0).
- DeBERTa-v3-base NLI (MNLI, FEVER, ANLI): does a passage entail or contradict the claim (369 MB, MIT).
"""

import os
import threading

from app.core.config import settings

# Must be set before huggingface_hub is imported; its default cache is on the system drive.
os.environ.setdefault("HF_HOME", str(settings.models_dir / "huggingface"))

SPACY_MODEL = "en_core_web_sm"
EMBEDDER = {"model": "sentence-transformers/all-MiniLM-L6-v2", "revision": "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"}
NLI = {"model": "MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli", "revision": "6f5cf0a2b59cabb106aca4c287eed12e357e90eb"}

_lock = threading.Lock()
_loaded: dict = {}


def _get(name, factory):
    with _lock:
        if name not in _loaded:
            _loaded[name] = factory()
        return _loaded[name]


def _spacy():
    import spacy

    return spacy.load(SPACY_MODEL)


def parse(text: str):
    return _get("spacy", _spacy)(text)


def _embedder():
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(EMBEDDER["model"], revision=EMBEDDER["revision"], device="cpu")


def embed(texts: list[str]):
    """Unit-length vectors, so a dot product is cosine similarity."""
    return _get("embedder", _embedder).encode(texts, normalize_embeddings=True, convert_to_numpy=True, batch_size=16)


def _nli():
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(NLI["model"], revision=NLI["revision"])
    # The published weights are 16-bit, which a CPU runs about 18 times slower than 32-bit.
    model = AutoModelForSequenceClassification.from_pretrained(NLI["model"], revision=NLI["revision"], dtype=torch.float32).eval()
    return tokenizer, model


def nli(pairs: list[tuple[str, str]]) -> list[dict[str, float]]:
    """(premise, hypothesis) pairs to entailment, neutral and contradiction probabilities."""
    import torch

    tokenizer, model = _get("nli", _nli)
    labels = {i: name.lower() for i, name in model.config.id2label.items()}
    out = []
    for i in range(0, len(pairs), 8):
        batch = pairs[i : i + 8]
        encoded = tokenizer(
            [p for p, _ in batch], [h for _, h in batch],
            truncation="only_first", max_length=512, padding=True, return_tensors="pt",
        )
        with torch.inference_mode():
            probs = model(**encoded).logits.softmax(-1).tolist()
        out += [{labels[j]: round(p, 4) for j, p in enumerate(row)} for row in probs]
    return out


CARD = {
    "sentences_and_entities": f"spaCy {SPACY_MODEL}",
    "relevance": f"{EMBEDDER['model']}@{EMBEDDER['revision'][:8]}",
    "stance": f"{NLI['model']}@{NLI['revision'][:8]}",
}
