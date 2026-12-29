# TruthLens AI

Multimodal misinformation and deepfake investigation platform.

**Status: working prototype of the full investigation workflow.** Upload images, video or audio, add a claim, and the app checks
each item, researches the claim in real sources, combines the findings and builds a downloadable report.
The video check looks at single frames, and the audio check missed all 40 modern AI voices tested. What is tested and what is not:
[evaluation summary](research/FINAL_EVALUATION_SUMMARY.md), [research report](research/FINAL_RESEARCH_REPORT.md),
[final architecture](docs/FINAL_SYSTEM_ARCHITECTURE.md), [demo guide](docs/FINAL_DEMO_GUIDE.md),
[submission readiness](docs/FINAL_SUBMISSION_READINESS_REPORT.md), [licence audit](research/MODEL_AND_DEPENDENCY_LICENSE_AUDIT.md),
[reproducibility](research/REPRODUCIBILITY_AND_EVIDENCE_REPORT.md).

Measured accuracy and limits: [research/README.md](research/README.md). Roadmap: [docs/plan.md](docs/plan.md).
Architecture: [docs/architecture.md](docs/architecture.md). API: [docs/api.md](docs/api.md).
Milestone 3 notes: [docs/milestone-3-notes.md](docs/milestone-3-notes.md). Progress log up to 2026-12-23: [PROGRESS.md](PROGRESS.md).

## Provisional claim evaluation (2026-12-28)

**AI-checked, not human-validated.** No person has approved the 50 expected labels yet, so these are not final accuracy figures.

| | Correct |
|---|---|
| All claims | 43 of 50 (86%) |
| Claims the engine researched | 35 of 42 (83.3%) |

The other 8 claims are opinions, predictions and a question, which are not researched. The set is small and mostly famous facts,
so expect lower accuracy on real posts. Errors and limits: [evaluation report](research/results/provisional_evaluation_report.md).

## Latest changes (2026-12-24, milestone 3.5)

- **Fact-check ratings** count only when the review is about the same claim, and each rating stays with its own claim
  when one page reviews several. Before this, a verdict could be reversed.
- **Ratings written as sentences** (Full Fact does this) can now refute a claim, but never support one.
- **Web search** looks at recognised publishers first, then at the whole web, for the same two searches per claim.
- **Quoted claims:** a page that quotes a claim in order to debunk it no longer counts as supporting it.
- **Mixed ratings** such as "Partly false" are background, not a verdict.
- **Sources:** AAP and Science Feedback's new address are recognised. Two addresses of one publisher, or stories from
  the same news agency, count once.
- **Failures:** a dropped connection affects only that provider, a rate limit is retried once, and unfinished research
  is shown as incomplete instead of inconclusive.
- **Security:** API clients no longer follow redirects, which could have sent a key to another host.
- **Live checks:** Tavily and Google Fact Check both return real results with working keys.
- **GPU:** the image detector was checked on an RTX 3050 Laptop (about 45 ms per image), with a working CPU fallback.

## What is left

1. **Human approval (pending):** have a person check the 50 labels by opening `research/claim_review.html` in a browser. An automated
   review with suggestions is in `research/claim_eval_review.csv`; none are human-checked yet.
2. Run the claim evaluation again on the approved labels (about 84 Tavily searches). **Human-validated accuracy has not been measured yet.**

Milestone status and next steps: [execution tracker](docs/48-hour-execution-tracker.md).

## Setup

Requires Python 3.11 to 3.13 and Node 22.22 or newer (react-router 8 needs 22.22).
The system drive is nearly full, so temporary files and caches go to D:.

```powershell
$env:TMP = "D:\TruthLensAI\tmp"; $env:TEMP = $env:TMP; mkdir -Force $env:TMP
cd backend
py -3.13 -m venv .venv
.venv\Scripts\python -m pip install --no-cache-dir -r requirements.txt
copy .env.example .env      # then add API keys if you have them
cd ..\frontend
npm install --cache .npm-cache
```

Models download on first use into `storage/models` (inside the project, so on D:):

| Model | Size | Used for | Runs on |
|---|---|---|---|
| Community Forensics ViT-S/16 | 87 MB | AI image detection | NVIDIA GPU, else CPU |
| SigLIP 2 base | 1.5 GB | Does the image match the claim | NVIDIA GPU, else CPU |
| wav2vec 2.0 XLS-R (Gustking) | 1.2 GB | Synthetic-voice check | NVIDIA GPU, else CPU |
| YuNet | under 1 MB | Faces in video frames | CPU |
| spaCy `en_core_web_sm` | 12 MB (pip package) | Sentences, entities | CPU |
| `sentence-transformers/all-MiniLM-L6-v2` | 91 MB | Passage relevance, duplicate detection | CPU |
| `MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli` | 369 MB | Does a passage support or contradict a claim | CPU |

## Run

In two terminals:

```powershell
cd backend;  .venv\Scripts\python -m uvicorn app.main:app --port 8010 --reload --reload-dir app
cd frontend; npm run dev
```

Open http://localhost:5173. API docs: http://127.0.0.1:8010/docs

## Test

```powershell
cd backend;  .venv\Scripts\python -m pytest
cd frontend; npm test; npm run build
```

## Configuration

Set in `backend/.env` or the environment:

| Variable | Default |
|---|---|
| `TRUTHLENS_STORAGE_DIR` | `storage/` |
| `TRUTHLENS_MODELS_DIR` | `storage/models/` |
| `TRUTHLENS_DATABASE_URL` | SQLite file in the storage folder |
| `TRUTHLENS_RESEARCH_PROVIDERS` | `["wikipedia", "web", "fact_check"]` |
| `TRUTHLENS_TAVILY_API_KEY` | empty: web search is skipped and reported as not configured |
| `TRUTHLENS_GOOGLE_FACTCHECK_API_KEY` | empty: fact-check search is skipped and reported as not configured |
| `TRUTHLENS_RESEARCH_TIMEOUT_S` | `15` seconds per provider request |
| `TRUTHLENS_MAX_CLAIMS_PER_RUN` | `20` statements extracted per text |
| `TRUTHLENS_MAX_RESEARCH_CLAIMS` | `10` claims researched per run |
| `TRUTHLENS_RESULTS_PER_QUERY` | `5` |

See [backend/.env.example](backend/.env.example). Wikipedia needs no key. Without the two keys, claim research
still runs on Wikipedia, but Wikipedia is a single publisher, so the rules cannot reach "supported" or
"contradicted" from it alone; results say which providers did not run and why.

- Tavily: sign up at https://tavily.com. The free tier is 1,000 searches a month; each claim uses 2.
- Google Fact Check Tools: create an API key in the Google Cloud console and enable "Fact Check Tools API".

The API has no authentication. Keep it bound to 127.0.0.1.

## Licence

The code in this repository is licensed under the [Apache License 2.0](LICENSE).

Third-party models, datasets, libraries, quoted sources and other outside material are not covered by it and keep their own licences.
Models are downloaded from their publishers and are not in this repository. Some published scores and cut-offs were derived from
OpenFakeTiny, whose parent dataset is CC BY-NC 4.0. Details: [licence audit](research/MODEL_AND_DEPENDENCY_LICENSE_AUDIT.md).
