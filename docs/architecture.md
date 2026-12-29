# Architecture

This page covers milestones 1 to 3. Agents, fusion, video, audio and reports: [FINAL_SYSTEM_ARCHITECTURE.md](FINAL_SYSTEM_ARCHITECTURE.md).

## Layout

```
backend/app/
  main.py                 FastAPI app, request size limit, startup resume of unfinished work
  core/config.py          Settings from TRUTHLENS_* environment variables or backend/.env
  database/models.py      SQLAlchemy tables (SQLite by default)
  api/                    health, investigations (milestones 1-2), claims (milestone 3)
  schemas/                Pydantic response models
  models/image/           AI image detector and forensics (milestone 2), image-claim match
  models/video/, audio/   Frame checks with face boxes, synthetic-voice check
  models/text/nlp.py      spaCy, MiniLM embeddings, DeBERTa NLI (milestone 3)
  services/analysis.py    Media analysis worker for images, video and audio (one thread, GPU)
  services/claims/        Claim Intelligence Engine (one thread, CPU)
frontend/src/
  pages/ClaimAnalysis.tsx Claim verification page (/claims)
  components/ClaimReport.tsx  One claim: classification, evidence, assessment
```

## Workflows

Media and claim work run on separate single-thread workers, so only one media job uses the 4 GB GPU at a time and the
CPU text models never wait for it.

| Runs on | Models |
|---|---|
| GPU, or CPU if there is none or it fails | Image detector (also used for video frames), SigLIP 2 image-claim match, wav2vec 2.0 voice check |
| CPU | YuNet face finder, spaCy, MiniLM, DeBERTa NLI |

Each GPU model loads on first use and stays loaded, so all three can be in GPU memory together.

### Image analysis (milestone 2)

Upload > save and hash > queue > metadata, integrity, forensics, AI detector > `image_analyses`.

### Claim Intelligence Engine (milestone 3)

```
POST /api/claims or /api/investigations/{id}/claim-runs           (in the request, under a second)
  text > spaCy sentences > rules > claims (verbatim spans, category, entities)
       > opinions, predictions, unclear: assessment "not_verifiable", never researched
POST /api/claim-runs/{id}/research                                (background worker)
  per verifiable claim:
  1. Retrieval     research.py   providers: Wikipedia (no key), Tavily web search, Google Fact Check
                                 Only text the provider returned is stored. Nothing is generated.
  2. Dedupe        sources.py    same normalized URL = one source
  3. Relevance     MiniLM        best 2 passages per source; below 0.35 = "unrelated"
  4. Stance        DeBERTa NLI   entailment or contradiction >= 0.7 = supports / contradicts, else context
                                 fact checks count only if the reviewed claim matches and the rating is clear
  5. Source check  sources.py    tier from source_tiers.json, primary or not, date, limitations
  6. Independence  pipeline.py   same publisher, same headline (syndicated copy) or near-identical passages
                                 (cosine >= 0.9) = one group
  7. Reasoning     reason.py     fixed rules > supported / contradicted / mixed / inconclusive
```

No language model writes or judges anything. The explanation is a template filled from the stored evidence,
and it cites evidence as `[E1]`, `[E2]`, which match the evidence positions in the API and the page.

### Status rules

| Claim run | Investigation (only when it has no files) |
|---|---|
| `extracted` | `pending` |
| `researching` | `processing` |
| `completed` (every provider answered) | `completed` |
| `failed` (a provider timed out or errored, or the pipeline crashed) | `partial`, because what other providers found is kept |

`POST /claim-runs/{id}/retry` researches only the claims with incomplete research; the others are not searched again.

A missing API key is not a failure: the provider is reported as `not_configured` and named in the limitations.
A timeout or error is a failure: the run is `failed`, each affected assessment has `research_complete: false`,
and what other providers found is kept. Investigations with files keep the media workflow's status;
the claim status is on the run. This is the stored status: once an agent run exists, the API shows the status of the newest run instead. Research interrupted by a restart is resumed and its partial evidence replaced.

## Data

New tables only, created by `create_all` on startup. Existing databases gain them without changes to
milestone 1-2 tables, so no migration tool is needed yet.

| Table | Holds |
|---|---|
| `claim_runs` | One extraction of an investigation's text, its status and the configuration used (models, thresholds, providers, rule version) |
| `claims` | Verbatim span, offsets, category, reasons, entities, whether it was selected for research |
| `claim_sources` | One row per URL per run: title, publisher, date and date kind, provider, quality indicators |
| `claim_evidence` | Passage, relationship to the claim, relevance, NLI probabilities, independence group, query |
| `claim_assessments` | Outcome, rule, explanation, cited evidence ids, provider status, indicators, limitations, open questions |

## Cross-modal Evidence Fusion contract

`GET /api/claim-runs/{id}/assessment` returns one `claim-report/1` record per claim with `modality: "text"`,
the investigation id, the verbatim claim and span, entities, category, supporting, contradicting and
contextual evidence, source references with quality indicators, the assessment, `confidence: null` and
unresolved questions. Image findings are already keyed by investigation and evidence id, so milestone 4 can
join both on `investigation_id`. `confidence` stays `null` until claim outcomes are calibrated on labelled data.
