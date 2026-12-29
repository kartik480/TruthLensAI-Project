# Progress

> **Historical log. Note added 2026-12-29:** the entries below describe the project on 2026-12-23 and are unchanged. Milestones 4 to 10 have
> working prototypes since then. Current status: [execution tracker](docs/48-hour-execution-tracker.md).

Last update: 2026-12-23. Roadmap: [docs/plan.md](docs/plan.md). Next-machine setup: [docs/handoff.md](docs/handoff.md).

| # | Milestone | Status |
|---|---|---|
| 1 | Project setup, upload API, dashboard | Done |
| 2 | AI image detection and forensics | Done (tag `milestone-2`) |
| 3 | Claim Intelligence Engine | Done, plus refinement; evaluation pending |
| 4 | Cross-modal Evidence Fusion (CEF) | Not started |
| 5-8 | Video and audio, evidence graph, reports, deployment | Not started |

## Changes made in milestone 3

**Claim engine** (`backend/app/services/claims/`, `backend/app/models/text/nlp.py`). No LLM anywhere.
- Extraction: spaCy splits text into sentences, each kept as an exact span of the input, with entities (people, places, organizations, dates, numbers).
- Classification: verifiable, opinion, prediction or unclear, with the reason. Only verifiable claims are researched.
- Research: Wikipedia (no key), Tavily web search and Google Fact Check (keys in `backend/.env`). A missing key is reported, never hidden.
- Stance: DeBERTa NLI model on the CPU; relevance and duplicate detection with MiniLM embeddings.
- Source assessment: publisher type from `source_tiers.json`, primary or secondary, dates, limitations. No invented reliability score.
- Independence: same URL, same publisher, same headline (syndicated copy) or near-identical text counts as one source.
- Reasoning: fixed rules give supported, contradicted, mixed, inconclusive or not verifiable, with cited evidence `[E1]`.
- Failures: a timeout or provider error marks the run `failed`, never `completed`. Interrupted research resumes on restart.

**Refinement**
- Evidence strength (none, weak, moderate, strong, conflicting) kept apart from per-passage model scores and overall uncertainty. `confidence` stays `null` until calibrated.
- Retrieval time stored and shown for every source, next to the publication date.
- `POST /api/claim-runs/{id}/retry` and a page button: researches only incomplete claims, without duplicating evidence.
- Claim page shows an evidence quality breakdown and a numbered source list.

**API**: `POST /api/claims`, `POST /api/investigations/{id}/claim-runs`, `POST /api/claim-runs/{id}/research`,
`POST /api/claim-runs/{id}/retry`, `GET /api/claim-runs`, `GET /api/claim-runs/{id}`, `/evidence`, `/assessment`. Details: [docs/api.md](docs/api.md).

**Database**: five new tables (`claim_runs`, `claims`, `claim_sources`, `claim_evidence`, `claim_assessments`). Milestone 1-2 tables unchanged.

**Frontend**: `/claims` page (input, status, extracted claims, evidence, assessment, quality, sources, retry); claim panel on the investigation page.

**Research tooling**: `research/claim_eval.csv` (50 draft-labelled claims) and `research/experiments/eval_claims.py`.

## Where it stands

- Tests (last run, on a 3.5 GB RAM laptop without GPU, real-model tests excluded): backend 63 passed, frontend 5 passed, build passed.
  With real model weights present, `test_real_text_models` also passed earlier.
- Live run against real Wikipedia worked. Tavily and Google Fact Check have not been run live (no keys yet).
- On the old laptop one claim took about 142 s (CPU only, memory swapping). Not yet measured on the gaming laptop.

## Remaining

1. Set up the gaming laptop ([docs/handoff.md](docs/handoff.md)), add API keys, run all tests including the real-model ones.
2. Measure research speed there.
3. Check the 50 evaluation labels by hand, add verified source URLs, set `human_checked` to `yes`.
4. Run `research/experiments/eval_claims.py` and record accuracy, false-supported and false-contradicted rates in `research/README.md`.
5. Test Tavily and Google Fact Check live.
6. Then milestone 4, Cross-modal Evidence Fusion: see the end of [docs/milestone-3-notes.md](docs/milestone-3-notes.md).

## Known limits

English only; rule-based classification has edge cases; the stance threshold is uncalibrated and does not compare
numbers exactly; Wikipedia alone always gives "inconclusive"; source tiers are a hand-made list; no authentication,
so keep the API on 127.0.0.1. Full list: [docs/milestone-3-notes.md](docs/milestone-3-notes.md).
