import json
import threading

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import func, select

from app.core.config import settings
from app.database.models import ClaimEvidence, ClaimRun, ClaimSource, Investigation
from app.database.session import SessionLocal
from app.main import app
from app.models.text import nlp as nlp_models
from app.services.claims import extract, pipeline, reason, research, sources
from app.services.claims.research import Hit
from tests.helpers import PNG, finish_analysis

client = TestClient(app)
TOWER = "The Eiffel Tower was completed in 1889 in Paris."
MIXED_TEXT = (
    f"{TOWER} I think it is the most beautiful building in the world. "
    "The tower will be demolished in 2050. They lied about it. Is the tower 330 metres tall?\n"
    "- Vaccines cause autism\n"
    "Paris is beautiful."
)


def finish_research():
    """The worker is single-threaded, so a no-op finishes only after everything queued before it."""
    pipeline._worker.submit(lambda: None).result(timeout=60)


def hit(url, passage, provider="web", **kw):
    return Hit(provider=provider, url=url, title=kw.pop("title", url), publisher=kw.pop("publisher", None),
               published_at=kw.pop("published_at", None), date_kind=kw.pop("date_kind", None),
               source_type=kw.pop("source_type", "web"), passages=[passage], **kw)


@pytest.fixture
def providers(monkeypatch, fake_nlp):
    """Script each provider: name -> list of hits, or an exception to raise. Configures keys for the web ones."""
    script = {"wikipedia": [], "web": [], "fact_check": []}

    def make(name):
        def call(query):
            result = script[name]
            if isinstance(result, BaseException):
                raise result
            return [Hit(**{**h.__dict__, "queries": []}) for h in (result(query) if callable(result) else result)]
        return call

    for name in script:
        monkeypatch.setitem(research.PROVIDERS, name, make(name))
    monkeypatch.setattr(settings, "tavily_api_key", SecretStr("test-key"))
    monkeypatch.setattr(settings, "google_factcheck_api_key", SecretStr("test-key"))
    return script


def submit(text):
    r = client.post("/api/claims", json={"text": text})
    assert r.status_code == 201, r.text
    return r.json()


def research_run(run, **body):
    r = client.post(f"/api/claim-runs/{run['id']}/research", json=body or None)
    assert r.status_code == 202, r.text
    finish_research()
    return client.get(f"/api/claim-runs/{run['id']}/assessment").json()


def investigation_status(investigation_id):
    return client.get(f"/api/investigations/{investigation_id}").json()["status"]


# Extraction and classification (real spaCy model)


def test_extraction_splits_and_classifies():
    claims = extract.extract(MIXED_TEXT)
    assert [c["category"] for c in claims] == ["verifiable", "opinion", "prediction", "unclear", "unclear", "verifiable", "opinion"]
    for c in claims:
        assert MIXED_TEXT[c["start"] : c["end"]] == c["text"]  # verbatim spans, never paraphrased
    assert claims[5]["text"] == "Vaccines cause autism"  # bullet marker stripped
    groups = {e["group"]: e["text"] for e in claims[0]["entities"]}
    assert groups["dates"] == "1889" and groups["locations"] == "Paris"
    assert claims[0]["specific"] and not claims[3]["specific"]
    assert "'they'" in claims[3]["reasons"][0].lower()


def test_single_claim_and_limit(monkeypatch):
    [claim] = extract.extract(TOWER)
    assert claim["category"] == "verifiable" and claim["text"] == TOWER
    monkeypatch.setattr(settings, "max_claims_per_run", 2)
    assert len(extract.extract(MIXED_TEXT)) == 2


@pytest.mark.parametrize("text, category", [
    ("In my opinion the new law is a disaster.", "opinion"),
    ("The government should raise taxes on sugar.", "opinion"),
    ("Inflation is expected to fall below 2% next year.", "prediction"),
    ("Prices might rise again.", "prediction"),
    ("The unemployment rate in Germany was 5.7% in March 2024.", "verifiable"),
    ("Water boils at 100 degrees Celsius at sea level.", "verifiable"),
    ("The Titanic sank in 1925.", "verifiable"),
    ("The old bridge near London.", "unclear"),
    ("The Great Wall of China is visible from the Moon with the naked eye.", "verifiable"),
])
def test_classification(text, category):
    assert extract.extract(text)[0]["category"] == category


# Submission, validation and persistence


def test_invalid_input_is_rejected():
    before = client.get("/api/stats").json()["total"]
    for body in ({"text": "   "}, {"text": ""}, {}, {"text": 5}, {"text": "x" * (settings.max_claim_chars + 1)}):
        assert client.post("/api/claims", json=body).status_code == 422
    assert client.post("/api/claims", data={"text": TOWER}).status_code == 422  # form posts refused
    assert client.get("/api/stats").json()["total"] == before


def test_submission_is_persisted(fake_nlp):
    run = submit(MIXED_TEXT)
    assert run["status"] == "extracted" and run["original_text"] == MIXED_TEXT
    assert investigation_status(run["investigation_id"]) == "pending"
    assert client.get(f"/api/claim-runs/{run['id']}").json() == run
    by_category = {c["category"]: c for c in run["claims"]}
    assert by_category["verifiable"]["assessment"] is None  # not researched yet
    opinion = by_category["opinion"]["assessment"]
    assert opinion["outcome"] == "not_verifiable" and opinion["confidence"] is None
    [summary] = client.get("/api/claim-runs", params={"investigation_id": run["investigation_id"]}).json()
    assert (summary["claims"], summary["verifiable"], summary["status"]) == (7, 2, "extracted")
    with SessionLocal() as db:
        stored = db.get(ClaimRun, run["id"])
        assert len(stored.claims) == 7 and stored.investigation.claim == MIXED_TEXT


def test_only_opinions_completes_without_research():
    run = submit("I think pineapple pizza is delicious. Everyone should try it.")
    assert run["status"] == "completed"
    assert {c["assessment"]["outcome"] for c in run["claims"]} == {"not_verifiable"}
    assert investigation_status(run["investigation_id"]) == "completed"
    assert client.post(f"/api/claim-runs/{run['id']}/research").status_code == 422


def test_existing_investigation_and_unknown_ids(fake_detector):
    created = client.post("/api/investigations", data={"claim": TOWER}).json()
    r = client.post(f"/api/investigations/{created['id']}/claim-runs")
    assert r.status_code == 201 and r.json()["claims"][0]["text"] == TOWER
    no_text = client.post("/api/investigations", files=[("files", ("a.png", PNG))]).json()
    finish_analysis()
    assert client.post(f"/api/investigations/{no_text['id']}/claim-runs").status_code == 422
    assert client.post("/api/investigations/nope/claim-runs").status_code == 404
    for path in ("", "/evidence", "/assessment"):
        assert client.get(f"/api/claim-runs/nope{path}").status_code == 404
    assert client.post("/api/claim-runs/nope/research").status_code == 404


# Research, evidence and assessment


def test_supported_claim_with_duplicate_sources(providers, fake_nlp):
    fake_nlp["completed in 1889"] = {"entailment": 0.95, "neutral": 0.04, "contradiction": 0.01}
    providers["web"] = [
        hit("https://www.reuters.com/world/tower?utm_source=x", "Reuters: the Eiffel Tower was completed in 1889 for the World's Fair in Paris.", published_at="2024-03-01"),
        hit("https://apnews.com/article/eiffel", "The iron lattice tower in Paris was completed in 1889, AP reported from the archive."),
        hit("https://example-blog.net/cats", "Unrelated: my cat likes sleeping on the sofa all afternoon."),
    ]
    providers["wikipedia"] = [hit("https://en.wikipedia.org/wiki/Eiffel_Tower", "Construction of the Eiffel Tower in Paris was completed in 1889.",
                                  provider="wikipedia", publisher="Wikipedia", source_type="encyclopedia", published_at="2026-12-01T10:00:00Z", date_kind="last edited")]
    run = submit(TOWER)
    report = research_run(run)
    [claim] = report["claims"]
    assert report["status"] == "completed" and report["research_complete"] is True
    assessment = claim["assessment"]
    assert assessment["outcome"] == "supported"
    assert assessment["indicators"]["independent_supporting_groups"] == 3
    assert {e["source"]["domain"] for e in claim["supporting"]} == {"reuters.com", "apnews.com", "en.wikipedia.org"}
    assert set(assessment["evidence_ids"]) == {e["id"] for e in claim["supporting"]}
    assert "[E1]" in assessment["explanation"]
    assert [e["source"]["domain"] for e in claim["unrelated"]] == ["example-blog.net"]
    assert claim["contradicting"] == [] and assessment["confidence"] is None
    assert "TRUTHLENS" not in " ".join(assessment["limitations"])  # every provider ran
    assert "1889" in claim["entities"][0]["text"] or any(e["group"] == "dates" for e in claim["entities"])
    reuters = next(e for e in claim["supporting"] if e["source"]["domain"] == "reuters.com")
    assert reuters["source"]["quality"]["tier"] == "established_news" and reuters["source"]["published_at"] == "2024-03-01"
    assert reuters["source"]["publisher"] == "reuters.com" and reuters["source"]["quality"]["publisher_basis"] == "web address"
    with SessionLocal() as db:
        # Both web queries returned the Reuters page; it is stored once.
        assert db.scalar(select(func.count()).select_from(ClaimSource).where(ClaimSource.run_id == run["id"], ClaimSource.domain == "reuters.com")) == 1
    assert investigation_status(run["investigation_id"]) == "completed"
    evidence = client.get(f"/api/claim-runs/{run['id']}/evidence").json()
    assert evidence["claims"][0]["supporting"] == claim["supporting"]


def test_repeated_report_is_not_independent(providers, fake_nlp):
    fake_nlp["completed in 1889"] = {"entailment": 0.9, "neutral": 0.05, "contradiction": 0.05}
    copy = "Officials said the Eiffel Tower in Paris was completed in 1889, according to a statement."
    providers["web"] = [hit("https://www.bbc.com/news/1", copy), hit("https://www.cnn.com/2024/x", copy), hit("https://www.bbc.co.uk/other", copy + " More.")]
    assessment = research_run(submit(TOWER))["claims"][0]["assessment"]
    assert assessment["indicators"]["independent_supporting_groups"] == 1
    assert assessment["outcome"] == "inconclusive"


def test_contradicting_and_mixed_evidence(providers, fake_nlp):
    fake_nlp["completed in 1889"] = {"entailment": 0.9, "neutral": 0.05, "contradiction": 0.05}
    fake_nlp["completed in 1925"] = {"entailment": 0.02, "neutral": 0.08, "contradiction": 0.9}
    against = [
        hit("https://www.nytimes.com/a", "Records show the Eiffel Tower in Paris was completed in 1925 after delays."),
        hit("https://www.theguardian.com/b", "Historians note the tower in Paris was completed in 1925, not earlier."),
    ]
    providers["web"] = against
    report = research_run(submit(TOWER))
    assert report["claims"][0]["assessment"]["outcome"] == "contradicted"
    assert len(report["claims"][0]["contradicting"]) == 2

    providers["web"] = against + [hit("https://www.census.gov/tower", "Federal records: the Eiffel Tower in Paris was completed in 1889.")]
    claim = research_run(submit(TOWER))["claims"][0]
    assert claim["assessment"]["outcome"] == "mixed"
    assert {"supports", "contradicts"} == {e["relation"] for e in claim["supporting"] + claim["contradicting"]}


def test_fact_check_rating_counts_only_for_the_same_claim(providers, fake_nlp, monkeypatch):
    same = {"entailment": 0.9, "neutral": 0.05, "contradiction": 0.05}
    other = {"entailment": 0.1, "neutral": 0.8, "contradiction": 0.1}
    monkeypatch.setattr(nlp_models, "nli", lambda pairs: [same if p == h else other for p, h in pairs])
    providers["fact_check"] = [
        hit("https://www.snopes.com/fact-check/tower", TOWER, provider="fact_check", source_type="fact_check",
            publisher="Snopes", rating="False", reviewed_claim=TOWER, published_at="2025-01-02", date_kind="reviewed"),
        hit("https://www.politifact.com/x", "Paris tower built for fair in 1889 was painted red", provider="fact_check",
            source_type="fact_check", publisher="PolitiFact", rating="False", reviewed_claim="..."),
    ]
    claim = research_run(submit(TOWER))["claims"][0]
    [contra] = claim["contradicting"]
    assert contra["rating"] == "False" and contra["source"]["quality"]["tier"] == "fact_checker"
    assert [e["source"]["publisher"] for e in claim["contextual"]] == ["PolitiFact"]


@pytest.mark.parametrize("rating, forward, reverse, relation", [
    ("False", 0.0, 0.0, "context"),  # similar wording about something else, e.g. another city as capital
    ("False", 0.9, 0.0, "context"),  # the review adds details, and those may be the false part
    ("False", 0.0, 0.9, "contradicts"),
    ("True", 0.9, 0.0, "supports"),
    ("True", 0.0, 0.9, "context"),  # the claim says more than what was reviewed
    ("Partly false", 0.9, 0.9, "context"),
    ("Not false", 0.9, 0.9, "context"),
    ("True but misleading", 0.9, 0.9, "context"),
    (None, 0.9, 0.9, "context"),
])
def test_fact_check_direction(rating, forward, reverse, relation):
    item = hit("https://www.snopes.com/x", "reviewed", source_type="fact_check", rating=rating)
    assert pipeline._relation(item, 0.99, {"entailment": forward, "contradiction": 0.0, "claim_entails_review": reverse}) == relation


@pytest.mark.parametrize("rating, refutes, same_claim, relation", [
    ("We have abundant evidence that the Earth is roughly spherical.", 0.9, 0.9, "contradicts"),
    ("We have abundant evidence that the Earth is roughly spherical.", 0.9, 0.1, "context"),
    ("This is broadly in line with the published figures.", 0.1, 0.9, "context"),
    ("Missing context. The nurse fainted for an unrelated reason.", 0.9, 0.9, "context"),
    ("Correct. Climate is also part of the science curriculum.", 0.9, 0.9, "context"),
    ("This isn\u2019t right. The figure is about 18%.", 0.0, 0.9, "contradicts"),
])
def test_sentence_ratings_can_only_refute(rating, refutes, same_claim, relation):
    item = hit("https://fullfact.org/x", "reviewed", source_type="fact_check", rating=rating)
    scores = {"entailment": 0.0, "claim_entails_review": same_claim, "rating_contradicts": refutes}
    assert pipeline._relation(item, 0.9, scores) == relation


@pytest.mark.parametrize("url, passage, relation", [
    ("https://science.feedback.org/x", "Observations show that the Earth is flat.", "context"),
    ("https://www.aljazeera.com/x", "## Myth 2: Bleach can cure COVID-19", "context"),
    ("https://www.bbc.com/x", "What he posted:\n> The Earth is flat.", "context"),
    ("https://www.bbc.com/x", "The Titanic sank in April 1912.", "supports"),
])
def test_quoting_a_claim_is_not_support(url, passage, relation):
    assert pipeline._relation(hit(url, passage), 0.9, {"entailment": 0.95}, passage) == relation
    # Debunking text still counts against a claim.
    assert pipeline._relation(hit(url, passage), 0.9, {"contradiction": 0.95}, passage) == "contradicts"


def test_sentence_rating_is_read_by_the_stance_model(providers, fake_nlp, monkeypatch):
    sentence = "Records show that the tower opened two years earlier."
    same = {"entailment": 0.9, "neutral": 0.05, "contradiction": 0.05}
    refutes = {"entailment": 0.0, "neutral": 0.1, "contradiction": 0.9}
    seen = []
    monkeypatch.setattr(nlp_models, "nli", lambda pairs: [seen.append(p) or (refutes if p == sentence else same) for p, _ in pairs])
    providers["fact_check"] = [
        hit(f"https://{host}/tower", TOWER, provider="fact_check", source_type="fact_check", rating=rating, reviewed_claim=TOWER)
        for host, rating in (("fullfact.org", sentence), ("snopes.com", "Unproven"), ("politifact.com", None))
    ]
    claim = research_run(submit(TOWER))["claims"][0]
    assert [e["rating"] for e in claim["contradicting"]] == [sentence]
    assert claim["supporting"] == [] and "Unproven" not in seen


def test_web_search_covers_recognised_publishers_then_the_whole_web(monkeypatch):
    bodies = []

    def handler(request):
        bodies.append(json.loads(request.content))
        return httpx.Response(200, json={"results": []})

    monkeypatch.setattr(settings, "tavily_api_key", SecretStr("test-key"))
    monkeypatch.setattr(research, "_client", lambda: httpx.Client(transport=httpx.MockTransport(handler)))
    for query in research.queries_for("web", {"text": TOWER, "entities": []}):
        assert research.web(query) == []
    recognised, everything = bodies
    assert "include_domains" not in everything
    domains = recognised["include_domains"]
    assert {"reuters.com", "fullfact.org", "who.int", "cdc.gov", "britannica.com"} <= set(domains)
    assert not {"wikipedia.org", "reddit.com", "arxiv.org"} & set(domains) and len(domains) <= 300  # Tavily's limit
    assert all(sources.tier_of(d)[0] in reason.QUALIFYING for d in domains)


def test_each_review_on_a_page_keeps_its_own_rating(providers, fake_nlp, monkeypatch):
    same = {"entailment": 0.9, "neutral": 0.05, "contradiction": 0.05}
    other = {"entailment": 0.1, "neutral": 0.8, "contradiction": 0.1}
    monkeypatch.setattr(nlp_models, "nli", lambda pairs: [same if p == h else other for p, h in pairs])
    url = "https://fullfact.org/online/tower/"

    def review(text, rating):
        return hit(url, text, provider="fact_check", source_type="fact_check", publisher="Full Fact", rating=rating, reviewed_claim=text)

    # The web search finds the same page first; that must not swallow the ratings either.
    providers["web"] = [hit(url, "Full Fact looks at the Eiffel Tower in Paris and when it was completed.")]
    providers["fact_check"] = [review("The Eiffel Tower in Paris was completed by aliens.", "False"), review(TOWER, "True")]
    run = submit(TOWER)
    claim = research_run(run)["claims"][0]
    assert [(e["excerpt"], e["rating"]) for e in claim["supporting"]] == [(TOWER, "True")]
    assert claim["contradicting"] == []
    assert sorted(str(e["rating"]) for e in claim["contextual"]) == ["False", "None"]
    assert len({e["independence_group"] for e in claim["supporting"] + claim["contextual"]}) == 1
    with SessionLocal() as db:  # still one stored source for the page
        assert db.scalar(select(func.count()).select_from(ClaimSource).where(ClaimSource.run_id == run["id"])) == 1


def test_one_publisher_or_agency_is_one_group(providers, fake_nlp):
    fake_nlp["1889"] = {"entailment": 0.9, "neutral": 0.05, "contradiction": 0.05}
    a, b = "The Eiffel Tower in Paris was completed in 1889.", "Paris saw its Eiffel Tower landmark finished during 1889 by engineers."
    wiki = dict(provider="wikipedia", publisher="Wikipedia", source_type="encyclopedia")
    for pair in (
        [hit("https://www.bbc.com/a", a), hit("https://www.bbc.co.uk/b", b)],
        [hit("https://www.cnn.com/a", "PARIS (Reuters) - " + a), hit("https://www.reuters.com/b", b)],
        [hit("https://en.wikipedia.org/wiki/A", a, **wiki), hit("https://fr.wikipedia.org/wiki/B", b)],
    ):
        providers["web"] = pair
        claim = research_run(submit(TOWER))["claims"][0]
        assert len(claim["supporting"]) == 2
        assert claim["assessment"]["indicators"]["independent_supporting_groups"] == 1
        assert claim["assessment"]["outcome"] == "inconclusive"
    providers["web"] = [hit("https://www.cnn.com/a", a), hit("https://www.reuters.com/b", b)]
    assert research_run(submit(TOWER))["claims"][0]["assessment"]["outcome"] == "supported"


def test_keys_are_sent_in_headers_and_never_redirected(monkeypatch):
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(302, headers={"location": "https://other.example/"})

    real = httpx.Client
    monkeypatch.setattr(research.httpx, "Client", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    monkeypatch.setattr(settings, "research_providers", ["web", "fact_check"])
    monkeypatch.setattr(settings, "tavily_api_key", SecretStr("secret-a"))
    monkeypatch.setattr(settings, "google_factcheck_api_key", SecretStr("secret-b"))
    status = research.search({"text": TOWER, "entities": []})[1]
    assert status["web"] == status["fact_check"] == "error: HTTP 302"
    assert [r.url.host for r in seen] == ["api.tavily.com", "factchecktools.googleapis.com"]
    assert seen[0].headers["authorization"] == "Bearer secret-a" and seen[1].headers["x-goog-api-key"] == "secret-b"
    assert not any("secret" in str(r.url) for r in seen)


def test_missing_credentials_are_reported_not_hidden(providers, fake_nlp, monkeypatch):
    monkeypatch.setattr(settings, "tavily_api_key", None)
    monkeypatch.setattr(settings, "google_factcheck_api_key", SecretStr("  "))
    health = client.get("/api/health").json()["research_providers"]
    assert health == {"wikipedia": "enabled", "web": "not_configured", "fact_check": "not_configured"}

    report = research_run(submit(TOWER))
    assessment = report["claims"][0]["assessment"]
    assert report["status"] == "completed"  # a missing key is a configuration gap, not a failure
    assert assessment["provider_status"] == {"wikipedia": "no_results", "web": "not_configured", "fact_check": "not_configured"}
    assert assessment["outcome"] == "inconclusive"
    assert "not evidence that the claim is false" in assessment["explanation"]
    assert any("TRUTHLENS_TAVILY_API_KEY" in line for line in assessment["limitations"])

    monkeypatch.setattr(settings, "research_providers", ["web", "fact_check"])
    run = submit(TOWER)
    r = client.post(f"/api/claim-runs/{run['id']}/research")
    assert r.status_code == 503 and "TRUTHLENS_TAVILY_API_KEY" in r.json()["detail"]
    assert client.get(f"/api/claim-runs/{run['id']}").json()["status"] == "extracted"


@pytest.mark.parametrize("error, status", [
    (httpx.ReadTimeout("slow"), "timeout"),
    (httpx.HTTPStatusError("boom", request=httpx.Request("GET", "https://x"), response=httpx.Response(500)), "error: HTTP 500"),
    (httpx.ConnectError("offline"), "error: ConnectError"),
    (ConnectionResetError("dropped"), "error: ConnectionResetError"),
    (AttributeError("a list, not an object"), "error: AttributeError"),
])
def test_provider_failure_marks_research_incomplete(providers, fake_nlp, error, status):
    fake_nlp["completed in 1889"] = {"entailment": 0.9, "neutral": 0.05, "contradiction": 0.05}
    providers["wikipedia"] = error
    providers["web"] = [hit("https://www.reuters.com/a", "The Eiffel Tower in Paris was completed in 1889.")]
    run = submit(TOWER)
    report = research_run(run)
    assessment = report["claims"][0]["assessment"]
    assert report["status"] == "failed" and report["research_complete"] is False
    assert assessment["provider_status"]["wikipedia"] == status
    assert assessment["research_complete"] is False
    assert "Research is incomplete" in assessment["explanation"]
    assert len(report["claims"][0]["supporting"]) == 1  # what other providers found is kept
    assert investigation_status(run["investigation_id"]) == "partial"
    assert client.get(f"/api/claim-runs/{run['id']}").json()["error"]
    [summary] = client.get("/api/claim-runs", params={"investigation_id": run["investigation_id"]}).json()
    assert summary["incomplete"] == 1 and summary["outcomes"] == {}


def test_pipeline_crash_concludes_nothing(providers, fake_nlp, monkeypatch):
    from app.models.text import nlp

    providers["web"] = [hit("https://www.reuters.com/a", "The Eiffel Tower in Paris was completed in 1889.")]
    monkeypatch.setattr(nlp, "nli", lambda pairs: (_ for _ in ()).throw(RuntimeError("secret path")))
    report = research_run(submit(TOWER))
    assessment = report["claims"][0]["assessment"]
    assert report["status"] == "failed"
    assert assessment["outcome"] == "inconclusive" and "RuntimeError" in assessment["explanation"]
    assert "secret" not in assessment["explanation"] and report["claims"][0]["supporting"] == []


def test_status_transitions_and_conflicts(providers, fake_nlp):
    started, release = threading.Event(), threading.Event()

    def slow(query):
        started.set()
        assert release.wait(20)
        return []

    providers["wikipedia"] = slow
    run = submit(f"{TOWER} I think it is lovely.")
    verifiable = [c["id"] for c in run["claims"] if c["category"] == "verifiable"]
    opinion = [c["id"] for c in run["claims"] if c["category"] == "opinion"]
    assert client.post(f"/api/claim-runs/{run['id']}/research", json={"claim_ids": opinion}).status_code == 422
    r = client.post(f"/api/claim-runs/{run['id']}/research", json={"claim_ids": verifiable})
    assert r.status_code == 202 and r.json()["status"] == "researching"
    assert started.wait(20)
    assert investigation_status(run["investigation_id"]) == "processing"
    assert client.post(f"/api/claim-runs/{run['id']}/research").status_code == 409
    assert client.post(f"/api/investigations/{run['investigation_id']}/claim-runs").status_code == 409
    release.set()
    finish_research()
    assert client.get(f"/api/claim-runs/{run['id']}").json()["status"] == "completed"
    assert investigation_status(run["investigation_id"]) == "completed"


def test_image_investigation_keeps_image_status(providers, fake_nlp, fake_detector):
    created = client.post("/api/investigations", data={"claim": TOWER}, files=[("files", ("a.png", PNG))]).json()
    finish_analysis()
    run = client.post(f"/api/investigations/{created['id']}/claim-runs").json()
    providers["wikipedia"] = httpx.ReadTimeout("slow")
    assert research_run(run)["status"] == "failed"
    assert investigation_status(created["id"]) == "completed"  # images analyzed; claim status is on the run


def test_restart_resumes_research_and_replaces_partial_evidence(providers, fake_nlp):
    fake_nlp["completed in 1889"] = {"entailment": 0.9, "neutral": 0.05, "contradiction": 0.05}
    providers["web"] = [hit("https://www.reuters.com/a", "The Eiffel Tower in Paris was completed in 1889.")]
    run = submit(TOWER)
    research_run(run)
    with SessionLocal() as db:
        stored = db.get(ClaimRun, run["id"])
        stored.status = "researching"
        stored.claims[0].assessment = None
        db.commit()
    pipeline.resume_unfinished()
    finish_research()
    report = client.get(f"/api/claim-runs/{run['id']}/assessment").json()
    assert report["status"] == "completed" and report["claims"][0]["assessment"]["outcome"] == "inconclusive"
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(ClaimEvidence).where(ClaimEvidence.claim_id == run["claims"][0]["id"])) == 1
        assert db.scalar(select(func.count()).select_from(ClaimSource).where(ClaimSource.run_id == run["id"])) == 1


def test_assessment_is_the_cef_contract(providers, fake_nlp):
    run = submit(f"{TOWER} I think it is lovely.")
    report = research_run(run)
    assert report["investigation_id"] == run["investigation_id"]
    keys = {"schema_version", "modality", "claim_id", "original_text", "text", "span", "entities", "category",
            "supporting", "contradicting", "contextual", "source_references", "assessment", "confidence", "unresolved_questions"}
    for claim in report["claims"]:
        assert keys <= claim.keys()
        assert claim["schema_version"] == "claim-report/1" and claim["confidence"] is None
        start, end = claim["span"]
        assert run["original_text"][start:end] == claim["text"]


def test_syndicated_copies_count_once(providers, fake_nlp):
    fake_nlp["1889"] = {"entailment": 0.9, "neutral": 0.05, "contradiction": 0.05}
    title = "Eiffel Tower finished in 1889, records show"
    providers["web"] = [
        hit("https://www.bbc.com/news/a", "Records show the Eiffel Tower in Paris was finished and completed in 1889.", title=title),
        hit("https://www.cnn.com/b", "Paris landmark: the Eiffel Tower was completed in 1889 by Gustave Eiffel's company.", title=title + "!"),
    ]
    claim = research_run(submit(TOWER))["claims"][0]
    assert len(claim["supporting"]) == 2
    assert {e["independence_group"] for e in claim["supporting"]} == {"bbc.com + cnn.com"}
    assert claim["assessment"]["outcome"] == "inconclusive"
    assert claim["assessment"]["indicators"]["evidence_strength"] == "weak"


def test_retry_researches_only_incomplete_claims(providers, fake_nlp):
    fake_nlp["1889"] = {"entailment": 0.9, "neutral": 0.05, "contradiction": 0.05}
    calls = []

    def wikipedia(query):
        calls.append(query)
        if "Berlin" in query and len(calls) < 3:
            raise httpx.ReadTimeout("slow")
        return [hit("https://en.wikipedia.org/wiki/X?utm_source=a", "The Eiffel Tower in Paris was completed in 1889; the Berlin Wall fell in 1989.",
                    provider="wikipedia", source_type="encyclopedia", publisher="Wikipedia")]

    providers["wikipedia"] = wikipedia
    run = submit(f"{TOWER} The Berlin Wall fell in November 1989.")
    assert client.post(f"/api/claim-runs/{run['id']}/retry").status_code == 422  # nothing researched yet
    first = research_run(run)
    tower, berlin = first["claims"]
    assert first["status"] == "failed" and tower["assessment"]["research_complete"] and not berlin["assessment"]["research_complete"]
    retrieved = tower["supporting"][0]["source"]["retrieved_at"]
    assert retrieved.endswith("Z")

    r = client.post(f"/api/claim-runs/{run['id']}/retry")
    assert r.status_code == 202 and r.json()["status"] == "researching"
    finish_research()
    second = client.get(f"/api/claim-runs/{run['id']}/assessment").json()
    assert second["status"] == "completed" and second["research_complete"]
    assert len(calls) == 3 and "Berlin" in calls[-1]  # the complete claim was not searched again
    kept = second["claims"][0]  # untouched: same evidence ids and assessment; only the shared source's retrieval time moved
    assert [e["id"] for e in kept["supporting"]] == [e["id"] for e in tower["supporting"]]
    assert kept["assessment"] == tower["assessment"]
    assert second["claims"][1]["assessment"]["research_complete"]
    assert second["claims"][1]["supporting"][0]["source"]["retrieved_at"] >= retrieved
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(ClaimSource).where(ClaimSource.run_id == run["id"])) == 1
        ids = [c["claim_id"] for c in second["claims"]]
        assert db.scalar(select(func.count()).select_from(ClaimEvidence).where(ClaimEvidence.claim_id.in_(ids))) == 2
    assert client.post(f"/api/claim-runs/{run['id']}/retry").status_code == 422
    assert client.post("/api/claim-runs/nope/retry").status_code == 404


# Pure functions


def test_source_assessment():
    assert sources.tier_of("data.census.gov")[0] == "official"
    assert sources.tier_of("www.gov.uk".removeprefix("www."))[0] == "unknown"  # gov.uk itself is a suffix rule
    assert sources.tier_of("ons.gov.uk")[0] == "official"
    assert sources.tier_of("pubmed.ncbi.nlm.nih.gov")[0] == "peer_reviewed"  # more specific than .gov
    assert sources.tier_of("evil-reuters.com")[0] == "unknown"
    assert sources.tier_of("news.bbc.co.uk")[0] == "established_news"
    assert sources.registered_domain("news.bbc.co.uk") == "bbc.co.uk"
    assert sources.normalize_url("http://www.x.com/a/?utm_source=t&id=2#top") == "https://x.com/a?id=2"
    assert sources.tier_of("aap.com.au")[0] == "established_news"
    assert sources.tier_of("science.feedback.org")[0] == "fact_checker"
    # Science Feedback's old and new addresses are one publisher.
    assert {sources.assess(f"https://{h}/x", None, None)["domain"] for h in ("science.feedback.org", "sciencefeedback.co", "healthfeedback.org", "climatefeedback.org")} == {"feedback.org"}
    quality = sources.assess("https://reddit.com/r/x", None, None)
    assert quality["tier"] == "user_generated" and not quality["strong"] and len(quality["limitations"]) == 2


def test_reason_rules():
    claim = {"category": "verifiable", "reasons": [], "entities": [{"group": "dates", "text": "1889", "label": "DATE"}]}
    ok = {"wikipedia": "ok"}

    def ev(relation, tier, group, n=[0]):
        n[0] += 1
        return {"ref": f"E{n[0]}", "id": str(n[0]), "relation": relation, "tier": tier, "group": group}

    assert reason.assess(claim, [ev("supports", "official", "a.gov")], ok)["outcome"] == "supported"
    weak = reason.assess(claim, [ev("supports", "user_generated", "x.com"), ev("supports", "unknown", "b.net")], ok)
    assert weak["outcome"] == "inconclusive" and "not counted" in weak["explanation"]
    assert reason.assess(claim, [ev("supports", "reference", "wikipedia.org"), ev("supports", "reference", "britannica.com")], ok)["outcome"] == "inconclusive"
    assert reason.assess(claim, [ev("contradicts", "official", "a.gov"), ev("supports", "established_news", "bbc.com")], ok)["outcome"] == "mixed"
    strength = lambda evidence: reason.assess(claim, evidence, ok)["indicators"]["evidence_strength"]  # noqa: E731
    assert strength([ev("supports", "official", "a.gov"), ev("supports", "established_news", "bbc.com")]) == "strong"
    assert strength([ev("supports", "official", "a.gov")]) == "moderate"
    assert strength([ev("supports", "established_news", "bbc.com"), ev("supports", "reference", "wikipedia.org")]) == "moderate"
    assert strength([ev("supports", "reference", "wikipedia.org")]) == "weak"
    assert strength([ev("supports", "unknown", "x.net"), ev("context", "official", "a.gov")]) == "none"
    assert strength([ev("contradicts", "official", "a.gov"), ev("supports", "established_news", "bbc.com")]) == "conflicting"
    opinion = reason.assess({**claim, "category": "opinion", "reasons": ["Says I think."]}, [], {})
    assert opinion["outcome"] == "not_verifiable" and opinion["evidence_ids"] == []


def test_wikipedia_provider_parses_api(monkeypatch):
    """The real provider code against a recorded-shape response, without network access."""

    def get(params):
        if params.get("list") == "search":
            return {"query": {"search": [{"title": "Eiffel Tower", "timestamp": "2026-12-01T10:00:00Z"}]}}
        text = "Intro line that is long enough to keep as a passage here.\n\nThe tower was completed in 1889. It is in Paris. It is tall. It is iron."
        return {"query": {"pages": [{"title": "Eiffel Tower", "fullurl": "https://en.wikipedia.org/wiki/Eiffel_Tower", "extract": text}]}}

    monkeypatch.setattr(research, "_wiki_get", get)
    [found] = research.wikipedia("Eiffel Tower Paris")
    assert found.url == "https://en.wikipedia.org/wiki/Eiffel_Tower" and found.date_kind == "last edited"
    assert found.passages[1] == "The tower was completed in 1889. It is in Paris. It is tall."
    assert research.keyword_query({"text": TOWER, "entities": [{"text": "The Eiffel Tower", "group": "locations"}, {"text": "1889", "group": "dates"}]}).startswith("The Eiffel Tower 1889")


def test_rate_limit_waits_once_then_reports(providers, fake_nlp, monkeypatch):
    import urllib.error

    waits, calls = [], []
    monkeypatch.setattr(research.time, "sleep", waits.append)

    def limited(until, retry_after):
        def call(query):
            calls.append(query)
            if len(calls) <= until:
                raise urllib.error.HTTPError("u", 429, "Too Many Requests", {"Retry-After": retry_after}, None)
            return []
        return call

    monkeypatch.setattr(settings, "research_providers", ["wikipedia"])
    for until, retry_after, status, expected_waits, expected_calls in [
        (1, "7", "no_results", [7], 2), (9, "7", "error: HTTP 429", [7], 2), (9, "3600", "error: HTTP 429", [], 1),
    ]:
        waits.clear(), calls.clear()
        providers["wikipedia"] = limited(until, retry_after)
        assert research.search({"text": TOWER, "entities": []})[1]["wikipedia"] == status
        assert (waits, len(calls)) == (expected_waits, expected_calls)


def test_stdlib_errors_are_mapped(providers, fake_nlp):
    import socket
    import urllib.error

    for error, status in [(urllib.error.HTTPError("u", 403, "Forbidden", {}, None), "error: HTTP 403"),
                          (urllib.error.URLError(socket.timeout("t")), "timeout"), (TimeoutError(), "timeout")]:
        providers["wikipedia"] = error
        assert research.search({"text": TOWER, "entities": []})[1]["wikipedia"] == status


def _cached(spec):
    from huggingface_hub import try_to_load_from_cache

    return isinstance(try_to_load_from_cache(spec["model"], "model.safetensors", revision=spec["revision"]), str)


@pytest.mark.skipif(not (_cached(nlp_models.NLI) and _cached(nlp_models.EMBEDDER)), reason="text model weights not downloaded")
def test_real_text_models():
    claim = "The Eiffel Tower was completed in 1889."
    supports, contradicts, unrelated = nlp_models.nli([
        ("The Eiffel Tower was completed in 1889 for the World Fair.", claim),
        ("The Eiffel Tower was completed in 1925.", claim),
        ("Paris is the capital of France.", claim),
    ])
    assert supports["entailment"] > 0.7 and contradicts["contradiction"] > 0.7 and unrelated["neutral"] > 0.7
    vectors = nlp_models.embed([claim, "Construction of the tower finished in March 1889.", "My cat sleeps on the sofa."])
    near, far = vectors[1:] @ vectors[0]
    assert near > pipeline.RELEVANCE_THRESHOLD > far
