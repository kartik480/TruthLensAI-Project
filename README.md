# TruthLens AI

Multimodal misinformation and deepfake investigation platform.

**Status: milestone 3 of 8 done, plus the 3.5 research fixes.** Uploaded images are analyzed with a real AI-generation detector plus
metadata, integrity and forensic checks. Text claims are extracted, classified, researched against real
sources and assessed by transparent rules, with every source linked. Video and audio are stored but not analyzed yet.

Measured accuracy and limits: [research/README.md](research/README.md). Roadmap: [docs/plan.md](docs/plan.md).
Architecture: [docs/architecture.md](docs/architecture.md). API: [docs/api.md](docs/api.md).
Milestone 3 notes: [docs/milestone-3-notes.md](docs/milestone-3-notes.md). Progress log up to 2026-12-23: [PROGRESS.md](PROGRESS.md).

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
- **Design only, not built:** [milestone 4 proposal](docs/milestone-4-proposal.md) and
  [image understanding](docs/image-understanding-design.md).

## What is left

Before milestone 4:

1. Have a person check the 50 labels: open `research/claim_review.html` in a browser. An automated review with suggestions is in
   `research/claim_eval_review.csv`; none are human-checked yet.
2. Run the real claim evaluation (about 84 Tavily searches). **Claim accuracy has not been measured yet.**

Then the remaining milestones:

| # | Milestone | Status |
|---|---|---|
| 4 | Cross-modal Evidence Fusion | Proposal written, not built |
| 5 | Video and audio analysis | Not started |
| 6 | Evidence graph and LangGraph agents | Not started |
| 7 | Full dashboard and reports | Not started |
| 8 | Testing, research evaluation, deployment | Not started |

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
