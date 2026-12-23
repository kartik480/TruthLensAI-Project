# Milestone 3 plan: Claim Intelligence Engine

Status: SUPERSEDED. Built as described in [milestone-3-notes.md](milestone-3-notes.md), which lists where it differs from this plan.

## 1. Current project (inspected)

- Backend: FastAPI, SQLAlchemy 2, SQLite. Tables `investigations`, `evidence`, `image_analyses`.
- Workflow: upload, save, one analysis thread, `pending > processing > completed/failed`, resume on restart. Images only.
- A claim is stored as text and never analyzed. Claim-only investigations stay `pending`.
- API: `/api/health`, `/api/investigations` (POST, GET, GET by id), `/api/evidence/{id}/image`, `/api/stats`, `/api/models/image`.
- Frontend: React, TypeScript, Vite, Tailwind. `/claims` is a placeholder. No frontend tests.
- Baseline (cloud Linux, Python 3.13, CPU torch, not your Windows setup): 31 tests passed, 1 skipped (real model weights absent). Frontend build passed.

Problems that affect this milestone:

1. `docs/plan.md` says Milestone 3 is "Video and text". This plan makes it claims only and moves video later.
2. `create_all` never alters tables. So Milestone 3 adds new tables only.
3. No authentication. New endpoints spend API credits, so they accept `application/json` only (blocks cross-site form posts).

## 2. Architecture

Two steps, so you can review claims before spending search credits.

```
Step A (extract)
text > LLM extraction > verbatim-span check > classification > status: awaiting_review

Step B (research, on selected claims)
claim > queries (neutral + counter) > fact-check lookup + web search + Wikipedia
      > safe fetch > text extraction > passage ranking (BM25)
      > stance (supports / contradicts / neutral) > source tier
      > duplicate clustering > rule-based verdict > report
```

Runs in its own thread, separate from image analysis. Image code paths do not change.

Status rule: if an investigation has images, `investigations.status` stays image-only. If it has none, it mirrors the claim run.

### Research approach

- **Extraction:** atomic claims as JSON. Each must quote its source span. A quote not found in the input is rejected.
- **Classification:** type (statistic, event, quote, science/health, history, other) and checkability (checkable, opinion, prediction, vague). Only checkable claims are researched.
- **Queries:** at most 3 per claim, including one that looks for contradiction. Reduces confirmation bias.
- **Stance:** local NLI model `MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli` (MIT, 369 MB), on CPU so it does not compete with the image detector for 4 GB VRAM. It is weak on numbers, dates and long passages. Measure it before trusting it.
- **Source reliability:** tiers from a versioned JSON list: official or primary, peer-reviewed, fact-checker, established news, reference, user-generated, unknown. Each shows its reason. No invented numeric score. Unknown stays unknown.
- **Independence:** same domain or near-identical text counts once.
- **Fact checks:** shown with publisher and rating. They do not decide the verdict, because the reviewed claim may differ from yours.

### Verdict rules (no LLM verdict)

"Strong" means official, peer-reviewed or established news. A passage counts only above the stance threshold.

| Result | Rule |
|---|---|
| Supported | 2+ independent strong sources support (or 1 official), none strong contradicts |
| Contradicted | Same, reversed |
| Mixed | Strong sources on both sides |
| Insufficient evidence | Everything else |

The report is built from a template: verdict, rule that fired, passages with links, fetch failures, limitations.

### Safety

- Fetcher: http/https only; block private, loopback and link-local addresses, rechecked on every redirect; 10 s timeout; 2 MB cap; HTML or text only.
- Fetched pages never reach the LLM, so page text cannot inject instructions into it.
- Keys live in `backend/.env` (already gitignored).

## 3. Dependencies

| Item | Use | Cost |
|---|---|---|
| `transformers`, `sentencepiece` | NLI model | Free |
| `trafilatura` | Article text extraction | Free |
| `httpx` (move from test to runtime) | All HTTP, no vendor SDKs | Free |
| Tavily API key | Web search | 1,000 credits per month free, 1 per basic search |
| Google Fact Check Tools key | Existing fact checks | API key |
| Wikipedia API | Reference lookup | No key |
| LLM (one of below) | Extraction only | See below |

Limits: 10 claims per run, 3 searches per claim, 5 pages per claim. Worst case 30 credits, about 33 full runs per month.

LLM options (behind one interface):

- **Gemini API free tier (recommended):** no disk or VRAM. Rate limited. Free-tier content is used by Google to improve products.
- **Ollama, about 2B model:** private and free, about 2.7 GB on disk (put on D:), weaker extraction.
- **Paid API:** best quality, costs money.

Not adding LangChain, LangGraph (Milestone 6), Redis or Alembic.

## 4. Data structures (all new tables)

| Table | Fields |
|---|---|
| `claim_runs` | id, investigation_id, status, stage, error, config JSON (models, rule version, limits), created_at, finished_at |
| `claims` | id, run_id, text, source_quote, start, end, type, checkability, selected, queries JSON, verdict, rule |
| `sources` | id, run_id, url, domain, title, publisher, published_at, tier, tier_reason, content_sha256, cluster_id, fetched_at, fetch_error |
| `claim_evidence` | id, claim_id, source_id, passage, stance, score, query |
| `fact_checks` | id, claim_id, publisher, rating, url, claim_reviewed |

Run status: `extracting > awaiting_review > researching > completed / failed`. Only short passages and a hash are stored, not whole pages.

## 5. API changes (additive)

| Endpoint | Behaviour |
|---|---|
| `POST /api/investigations/{id}/claim-runs` | Extract. 202. 409 if one is running, 422 no text, 503 not configured |
| `GET /api/claim-runs/{id}` | Full run with claims, evidence, sources |
| `POST /api/claim-runs/{id}/research` | Body `{claim_ids: []}`. 202 |
| `GET /api/investigations/{id}` | Adds `claim_run` summary |
| `GET /api/health` | Adds which providers are configured |
| `GET /api/stats` | Adds claim counts |

## 6. Code layout

- `backend/app/services/claims/`: `pipeline, extract, search, fetch, rank, stance, reliability, verdict`
- `backend/app/api/claims.py`, `backend/app/schemas/claims.py`, models added to `database/models.py`
- Frontend: `pages/Claims.tsx`, `components/ClaimReport.tsx`, panel in `InvestigationDetail.tsx`, types in `api.ts`, text updates in `NewInvestigation.tsx` and `Planned` routes, README and `docs/plan.md`

## 7. Testing

- Existing 31 tests pass unchanged.
- Unit: verdict rule table, tiering, duplicate clustering, span validation, SSRF blocks (including redirect to 127.0.0.1).
- Integration with fake LLM, search and fetch (no network): happy path, no results, timeouts, rate limit, restart resume, image plus claim together.
- Upgrade: open a Milestone 2 database, new tables appear, old data intact.
- Frontend: `npm run build` and a manual checklist.
- Evaluation: stance accuracy on a FEVER-style subset (check licence first) and 30 hand-labelled current claims. Report false "Supported" and "Contradicted" rates. If stance is poor, compare an LLM judge before release.

## 8. Build order (one commit each, tests green)

1. Tables, API skeleton, fake providers.
2. Extraction, classification, review UI.
3. Search, safe fetch, ranking.
4. Stance, tiers, verdict rules.
5. Report UI, evaluation, docs.

## 9. Limits

- English only. Hindi and other languages are not handled.
- Text claims only. No claims from image OCR, video or audio.
- "Supported" means sources found agree. It is not proof of truth.

## 10. Decisions needed

1. LLM: Gemini free tier, Ollama, or paid?
2. English only acceptable?
3. Move video to a later milestone?
