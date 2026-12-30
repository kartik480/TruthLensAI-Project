"""Why a claim is inconclusive: read from the saved report, true to the rules that decided, and never stored."""

import copy
import json
from itertools import combinations_with_replacement, product

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.database.models import InvestigationRun
from app.database.session import SessionLocal
from app.main import app
from app.services import report
from app.services.claims import reason
from tests.test_claims import hit, providers  # noqa: F401  (fixture)
from tests.test_workflow import TOWER, investigate, supported

client = TestClient(app)
CLAIM = {"category": "verifiable", "reasons": [], "entities": []}
YES, NO = {"entailment": 0.95, "neutral": 0.04, "contradiction": 0.01}, {"entailment": 0.01, "neutral": 0.04, "contradiction": 0.95}


def saved(rows, outcome="inconclusive", uncertainty=(), **claim):
    """A minimal saved report. rows: (relation, tier)."""
    return {
        "claims": [{"id": "c", "text": "A claim.", "outcome": outcome, "complete": True, "explanation": "Written by the rules.", **claim}],
        "sources": [{"id": f"s{n}", "url": f"https://x.org/{n}", "title": f"Page {n}", "tier": tier, "relations": [{"claim_id": "c", "relation": relation, "position": n, "excerpt": "Text.", "rating": None}]}
                    for n, (relation, tier) in enumerate(rows, 1)],
        "fusion": {"assessment": {"uncertainty": list(uncertainty)}},
    }


def why(*args, **kw):
    return report.why_inconclusive(saved(*args, **kw)).get("c")


def test_every_reason_is_true_for_the_evidence_that_the_rules_saw():
    kinds = list(product(("supports", "contradicts", "context"), ("official", "established_news", "reference", "unknown"), "ab"))
    seen = set()
    for size in range(4):
        for rows in combinations_with_replacement(kinds, size):
            evidence = [{"ref": f"E{n}", "id": str(n), "relation": r, "tier": t, "group": g} for n, (r, t, g) in enumerate(rows, 1)]
            outcome = reason.assess(CLAIM, evidence, {"web": "ok"})["outcome"]
            reasons = why([(r, t) for r, t, _ in rows], outcome)
            if outcome != "inconclusive":
                assert reasons is None
                continue
            assert reasons and "Reason not established" not in [x["title"] for x in reasons], rows
            counted = [(r, t, g) for r, t, g in rows if r != "context" and t in reason.QUALIFYING]
            for x in reasons:
                text, cited = x["text"], [rows[int(p["label"][1:]) - 1] for p in x["passages"]]
                key = next(k for k in ("both ways", "one independent source", "only one source", "reference works", "not counted", "background only", "No relevant passage") if k in text)
                seen.add(key)
                assert {
                    "both ways": {r for r, *_ in counted} == {"supports", "contradicts"} and cited == counted,
                    "one independent source": len(counted) > 1 and len({g for *_, g in counted}) == 1 and cited == counted,
                    "only one source": len(counted) == 1 and cited == counted,
                    "reference works": {t for _, t, _ in counted} == {"reference"} and cited == counted,
                    "not counted": cited and all(t == "unknown" and r != "context" for r, t, _ in cited),
                    "background only": rows and all(r == "context" for r, *_ in rows) and len(cited) == len(rows),
                    "No relevant passage": not rows,
                }[key], (rows, text)
    assert len(seen) == 7


@pytest.mark.parametrize("rows, extra", [
    ([], {"explanation": ""}),  # the written explanation is gone
    ([("supports", None)], {}),  # the kind of publisher was not saved
    ([("supports", "official")], {}),  # today's rules would have decided, so these cannot explain it
])
def test_missing_or_odd_data_gives_neutral_wording(rows, extra):
    assert why(rows, **extra) == [{"title": "Reason not established", "text": "The saved data does not show a precise reason for this outcome.", "passages": []}]


def test_source_coverage_is_named_only_when_it_was_limited():
    titles = lambda **kw: [x["title"] for x in why([("context", "reference")], **kw)]  # noqa: E731
    assert titles() == ["Claim details could not be verified"]
    assert titles(complete=False)[-1] == titles(uncertainty=[f"{report.UNSEARCHED}: Web search (no API key)."])[-1] == "Limited source coverage"
    assert [x["title"] for x in why([], complete=False)] == ["Limited source coverage"]  # nothing found means little when the search did not finish


def test_page_and_download_explain_one_source_and_link_to_it(providers, fake_nlp):  # noqa: F811
    supported(providers, fake_nlp)
    providers["web"] = providers["web"][:1]
    run = investigate(claim=TOWER)
    [claim] = run["report"]["claims"]
    [x] = run["inconclusive_reasons"][claim["id"]]
    assert claim["outcome"] == "inconclusive" and x["text"] == "1 passage from recognised sources supports the claim, but it is only one source, and at least two are needed."
    [source] = run["report"]["sources"]
    assert x["passages"] == [{"id": f"{source['id']}-0", "label": "E1"}]
    page = client.get(f"/api/runs/{run['id']}/report.html").text
    assert "Why this is inconclusive" in page and x["text"] in page
    assert f'href="#passage-{source["id"]}-0">E1</a>' in page and page.count(f'id="passage-{source["id"]}-0"') == 1
    with SessionLocal() as db:  # nothing was added to the saved record
        stored = db.get(InvestigationRun, run["id"]).report
        assert stored == run["report"] and "inconclusive_reasons" not in json.dumps(stored)


def test_conflict_cites_both_sides(providers, fake_nlp):  # noqa: F811
    fake_nlp.update({"completed in 1889": YES, "completed in 1925": NO})
    providers["web"] = [hit("https://reuters.com/a", "The Eiffel Tower in Paris was completed in 1889 for the fair."), hit("https://bbc.co.uk/b", "Records say the Eiffel Tower in Paris was completed in 1925 after delays.")]
    run = investigate(claim=TOWER)
    [[x]] = run["inconclusive_reasons"].values()
    assert x["title"] == "Conflicting evidence" and "(1 supporting, 1 contradicting)" in x["text"] and [p["label"] for p in x["passages"]] == ["E1", "E2"]


def test_other_outcomes_and_runs_without_a_report_have_no_reason(providers, fake_nlp, monkeypatch):  # noqa: F811
    supported(providers, fake_nlp)
    run = investigate(claim=TOWER)
    assert run["report"]["claims"][0]["outcome"] == "supported" and run["inconclusive_reasons"] == {}
    assert "Why this is inconclusive" not in client.get(f"/api/runs/{run['id']}/report.html").text
    from app.agents import workflow
    monkeypatch.setitem(workflow.FUNCTIONS, "evidence_reasoning", lambda *a: 1 / 0)
    assert investigate(claim=TOWER)["inconclusive_reasons"] == {}


def test_unsearched_service_reaches_the_reason(providers, fake_nlp, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "google_factcheck_api_key", None)
    [reasons] = investigate(claim=TOWER)["inconclusive_reasons"].values()
    assert [x["title"] for x in reasons] == ["Insufficient relevant evidence", "Limited source coverage"]


def test_older_report_is_explained_unchanged_and_escaped(providers, fake_nlp):  # noqa: F811
    supported(providers, fake_nlp)
    providers["web"] = providers["web"][:1]
    old = investigate(claim=TOWER)["report"]
    old["sources"][0].update(title="<script>")
    del old["sources"][0]["relations"][0]["position"], old["cross_modal"]
    before = copy.deepcopy(old)
    page = report.to_html(old)
    assert old == before and "&lt;script&gt;</a>" in page and "<script" not in page
