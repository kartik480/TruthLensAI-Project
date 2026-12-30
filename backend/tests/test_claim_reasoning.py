"""M12 experiment (research/experiments/claim_reasoning.py) beside today's rules. All passages are invented and the stance scores are given,
so these tests check the reasoning and not the language models. Where today's app differs, the test records what it does now."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.append(str(ROOT / "research" / "experiments"))
import claim_reasoning as m12  # noqa: E402

BRIDGE = "The Varnholt Bridge was completed in 1931."
YES, NO, NEITHER = {"entailment": 0.95, "contradiction": 0.01}, {"entailment": 0.01, "contradiction": 0.95}, {"entailment": 0.1, "contradiction": 0.1}
OK = {"wikipedia": "ok", "web": "ok"}
SAYS = "The Varnholt Bridge was completed in 1931 after four years of work."
DENIES = "The Varnholt Bridge was completed in 1958."


def row(text, scores, domain="news-a.example", tier="established_news", topic=0.8, sentence_scores=None, title="", rating=None):
    relation = rating or m12.as_app("", text, scores)
    sentences = [{**s, **(sentence_scores or scores), "topic": topic} for s in m12.split(text)]
    return {"id": text, "excerpt": text, "relation": relation, "scores": scores, "domain": domain, "group": domain, "tier": tier, "title": title,
            "title_words": m12._lemmas(m12.nlp.parse(title)), "source_type": "fact_check" if rating else "web", "sentences": sentences}


def judge(rows, claim=BRIDGE, status=OK, category="verifiable"):
    c = {"text": claim, "category": category, "reasons": [], "entities": [], "status": status, "rows": rows, "meaning": m12.understand(claim)}
    return m12.decide_as_app(c), m12.decide(c, rows, status)


def relation(text, scores, claim=BRIDGE, **k):
    return m12.read(m12.understand(claim), row(text, scores, **k))


@pytest.mark.parametrize("claim, text, scores, expected, why", [
    (BRIDGE, SAYS, YES, "direct_support", "States it directly"),
    (BRIDGE, "The Varnholt Bridge was not completed in 1931.", NO, "direct_contradiction", "States the opposite"),
    # wrong date: the right subject and event with another year refutes the claim, and never supports it
    (BRIDGE, DENIES, NO, "direct_contradiction", "Same event, other year"),
    (BRIDGE, DENIES, YES, "contextual_support", "Other year"),
    # wrong subject
    (BRIDGE, "The Kellmar Bridge was completed in 1931.", YES, "unrelated", "Different subject"),
    ("World War I began in 1939.", "World War II began in 1939.", NO, "unrelated", "Different subject"),
    # wrong event
    ("Mira Dolenz won the Harsk Prize in 1950.", "Mira Dolenz moved to Velmora in 1950.", NO, "contextual_contradiction", "Same subject, other event"),
    ("A farmer in Harsk grew a 40 kilogram melon in 2019.", "A farmer in Velmora grew a 90 kilogram melon in 2016.", NO, "contextual_contradiction", "A similar event does not refute this one"),
    # headings without factual content
    (BRIDGE, "Varnholt Bridge Completed 1931 - History, Photos and Facts", YES, "insufficient", "Only headings, fragments or questions"),
    (BRIDGE, "Was the Varnholt Bridge completed in 1931?", YES, "insufficient", "Only headings, fragments or questions"),
    # weak context
    (BRIDGE, "The Varnholt Bridge attracts many visitors every summer.", NEITHER, "insufficient", "Neither supports nor contradicts"),
    (BRIDGE, "The Varnholt Bridge was completed on schedule.", YES, "contextual_support", "Does not state 1931"),
])
def test_passage_relation(claim, text, scores, expected, why):
    assert relation(text, scores, claim, topic=0.5) == (expected, why)


def test_a_sentence_alone_is_context_when_the_passage_does_not_agree():
    assert relation(DENIES, NEITHER, sentence_scores=NO)[0] == "contextual_contradiction"


def test_page_that_names_the_subject_elsewhere():
    assert relation("The Kellmar Bridge was completed in 1931.", YES, title="Varnholt Bridge and its neighbours") == ("contextual_support", "Subject named only elsewhere on the page")


def test_several_supporting_passages():
    app, new = judge([row(SAYS, YES), row("Workers completed the Varnholt Bridge in 1931.", YES, "news-b.example")])
    assert (app, new["outcome"], new["state"]) == ("supported", "supported", "decided")
    assert "Support: E1, E2." in new["explanation"]


def test_irrelevant_passage_among_strong_evidence():
    rows = [row(SAYS, YES), row("Workers completed the Varnholt Bridge in 1931.", YES, "news-b.example"), row("The Kellmar Bridge was completed in 1958.", NO, "news-c.example")]
    app, new = judge(rows)
    assert (app, new["outcome"]) == ("mixed", "supported")  # today one stray passage makes the claim mixed
    assert "1 x Different subject" in new["explanation"]


def test_headings_do_not_decide():
    title = "Varnholt Bridge Completed 1931 - History, Photos and Facts"
    app, new = judge([row(title, YES), row(title + " Page", YES, "news-b.example")])
    assert (app, new["outcome"], new["state"]) == ("supported", "inconclusive", "background_only")


def test_copied_report_counts_once():
    report = "The Varnholt Bridge was completed in 1931, the ministry said on Tuesday in a statement about old bridges in the north."
    app, new = judge([row(report, YES), row(report + " Read more.", YES, "news-b.example")])
    assert (app, new["outcome"], new["state"]) == ("supported", "inconclusive", "thin")  # stored groups are given apart here


def test_same_short_fact_in_other_words_is_not_a_copy():
    a, b = m12.group([row(SAYS, YES), row("Workers completed the Varnholt Bridge in 1931.", YES, "news-b.example")])
    assert a != b


def test_independent_sources_that_disagree_stay_mixed():
    rows = [row(SAYS, YES), row("Workers completed the Varnholt Bridge in 1931.", YES, "news-b.example"),
            row(DENIES, NO, "news-c.example"), row("Records show the Varnholt Bridge was completed in 1958.", NO, "news-d.example")]
    app, new = judge(rows)
    assert (app, new["outcome"], new["state"]) == ("mixed", "mixed", "sources_disagree")
    assert "Support: E1, E2. Contradiction: E3, E4." in new["explanation"]


@pytest.mark.parametrize("supporters, outcome", [(2, "mixed"), (3, "supported")])
def test_lone_dissent_is_outvoted_only_by_a_clear_majority_and_stays_visible(supporters, outcome):
    texts = [SAYS, "Workers completed the Varnholt Bridge in 1931.", "In 1931 the Varnholt Bridge was completed by the state."]
    app, new = judge([row(t, YES, f"news-{n}.example") for n, t in enumerate(texts[:supporters])] + [row(DENIES, NO, "news-z.example")])
    assert (app, new["outcome"]) == ("mixed", outcome)
    assert f"Contradiction: E{supporters + 1}." in new["explanation"]
    assert new["state"] == ("decided_with_dissent" if outcome == "supported" else "sources_disagree")


def test_official_dissent_is_never_outvoted():
    texts = [SAYS, "Workers completed the Varnholt Bridge in 1931.", "In 1931 the Varnholt Bridge was completed by the state."]
    _, new = judge([row(t, YES, f"news-{n}.example") for n, t in enumerate(texts)] + [row(DENIES, NO, "ministry.example", "official")])
    assert new["outcome"] == "mixed"


def test_publisher_read_both_ways_counts_for_neither_side():
    _, new = judge([row(SAYS, YES, "ministry.example", "official"), row(DENIES, NO, "ministry.example", "official")])
    assert new["outcome"] == "inconclusive" and "read both ways" in new["explanation"]


def test_insufficient_and_missing_evidence_are_told_apart():
    states = {
        "thin": [row(SAYS, YES)],
        "background_only": [row("The Varnholt Bridge attracts many visitors every summer.", NEITHER)],
        "nothing_found": [],
        "thin_and_divided": [row(SAYS, YES, tier="reference"), row(DENIES, NO, "news-b.example", "reference")],
    }
    for state, rows in states.items():
        app, new = judge(rows)
        assert (app, new["outcome"], new["state"]) == ("inconclusive", "inconclusive", state)
    assert "not evidence that the claim is false" in judge([])[1]["explanation"]


def test_unverifiable_claim():
    app, new = judge([], "The Varnholt Bridge is the most beautiful bridge.", category="opinion")
    assert (app, new["outcome"], new["state"]) == ("not_verifiable", "not_verifiable", "not_researched")


def test_partial_research_is_said():
    app, new = judge([row(SAYS, YES)], status={"wikipedia": "ok", "web": "timeout"})
    assert (app, new["outcome"], new["state"]) == ("inconclusive", "inconclusive", "research_incomplete")
    assert "Research is incomplete: web." in new["explanation"]


def test_fact_checker_counts_only_through_its_rating():
    assert relation(SAYS, YES, tier="fact_checker")[0] == "contextual_support"
    assert relation("Claim: the bridge was completed in 1931", NEITHER, rating="contradicts")[0] == "direct_contradiction"


def test_without_checks_the_experiment_is_the_app():
    rows = [row(SAYS, YES), row("Workers completed the Varnholt Bridge in 1931.", YES, "news-b.example"), row(DENIES, NO, "news-c.example")]
    c = {"text": BRIDGE, "category": "verifiable", "reasons": [], "entities": [], "status": OK, "rows": rows, "meaning": m12.understand(BRIDGE)}
    assert m12.decide(c, rows, OK, frozenset())["outcome"] == m12.decide_as_app(c) == "mixed"


def test_app_does_not_use_the_experiment():
    assert not [p for p in (ROOT / "backend" / "app").rglob("*.py") if "claim_reasoning" in p.read_text(encoding="utf-8")]
