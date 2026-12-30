# TruthLens AI

Multimodal misinformation and deepfake investigation platform.

**Status: working prototype of the full investigation workflow.** Upload images, video or audio, add a claim, and the app checks
each item, researches the claim in real sources, combines the findings and builds a downloadable report.
The video check looks at single frames, and the audio check missed all 40 modern AI voices tested. What is tested and what is not:
[evaluation summary](research/FINAL_EVALUATION_SUMMARY.md), [research report](research/FINAL_RESEARCH_REPORT.md),
[final architecture](docs/FINAL_SYSTEM_ARCHITECTURE.md), [demo guide](docs/FINAL_DEMO_GUIDE.md),
[submission readiness](docs/FINAL_SUBMISSION_READINESS_REPORT.md), [licence audit](research/MODEL_AND_DEPENDENCY_LICENSE_AUDIT.md), [credits](docs/ATTRIBUTION.md),
[reproducibility](research/REPRODUCIBILITY_AND_EVIDENCE_REPORT.md), [completion report](docs/FINAL_COMPLETION_REPORT.md),
[human review guide](research/HUMAN_REVIEW_GUIDE.md).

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

**Python 3.11 (64-bit) on Windows is the version this project is developed and tested with** (3.11.15). The main packages also publish files for
3.12 and 3.13, but the project has not been tested on them. Node must be 22.22 or newer (react-router 8 needs it); use a 22.x or 24.x release.

These steps have not been tried on a fresh computer yet. Run them from the project folder. The first line sends temporary files to D:
because the system drive of the development laptop is nearly full. Change it or leave it out on other computers.

```powershell
$env:TMP = "D:\TruthLensAI\tmp"; $env:TEMP = $env:TMP; mkdir -Force $env:TMP
cd backend
py -3.11 -m venv .venv
.venv\Scripts\python -m pip install --no-cache-dir -r requirements.txt
copy .env.example .env      # then add API keys if you have them
cd ..\frontend
npm install --cache .npm-cache
```

### Models

The app downloads its models from Hugging Face the first time each one is needed, into `storage/models` (inside the project). No account
or key is needed. Allow about 3.3 GB and a stable connection, and run one image, one video or audio file and one claim to fetch them all.
You can also copy `storage/models` from a computer that already has them.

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

Use two PowerShell windows, both opened in the project folder.

```powershell
# Window 1: backend
cd backend
.venv\Scripts\python -m uvicorn app.main:app --port 8010
```

```powershell
# Window 2: frontend
cd frontend
npm run dev
```

Open http://localhost:5173 (`127.0.0.1:5173` does not work). API docs: http://127.0.0.1:8010/docs.
While changing backend code, add `--reload --reload-dir app` to the first command.

### `HF_HUB_OFFLINE`

Run `$env:HF_HUB_OFFLINE = "1"` in window 1 before the backend command to stop the app from contacting Hugging Face. Claim research still
uses the internet.

- **Use it** for demos and poor connections, once every model has been downloaded. Without it, a run with no internet took 136 seconds
  instead of 26, because the app kept retrying Hugging Face.
- **Do not use it** on a new computer, or after deleting `storage/models`: missing models cannot download.
  To undo it, run `Remove-Item Env:HF_HUB_OFFLINE` and start the backend again.

## Troubleshooting (Windows)

| Problem | What to do |
|---|---|
| `py -3.11` finds no Python | Run `py -0` to list the installed versions. Install 64-bit Python 3.11 from python.org, then open a new PowerShell window |
| Backend: port 8010 is already in use | Close the older backend window. To find the program: `Get-NetTCPConnection -LocalPort 8010 -State Listen \| Select-Object OwningProcess`, then `Get-Process -Id <number>`. Keep port 8010, because the frontend expects it |
| Frontend: port 5173 is already in use | Close the older frontend window. The same command with 5173 finds the program |
| A model is missing or its download stopped | Remove `HF_HUB_OFFLINE` as shown above, check the internet connection and free disk space, start the backend and run the example again |
| A research provider is unavailable | Check the internet connection and the keys in `backend/.env`, start the backend again, then choose "Run again". A provider without a key is skipped, and the report says so. After adding a key, start a **new** investigation, because "Run again" reuses finished research |
| An investigation shows "Partial" | At least one step could not finish, often because a provider did not answer. The step list shows which one. The other findings are still valid. Choose "Run again" to retry |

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
| `TRUTHLENS_ALLOWED_HOSTS` | `["localhost", "127.0.0.1"]`: other host names are refused |
| `TRUTHLENS_ALLOWED_ORIGINS` | the page on port 5173 and the API docs on port 8010, on `localhost` and `127.0.0.1`: other websites cannot send requests |
| `TRUTHLENS_MAX_POSTS_PER_MINUTE` | `60`, shared by everyone |
| `TRUTHLENS_MAX_QUEUED` | `20` unfinished jobs of each kind |
| `TRUTHLENS_MAX_VIDEO_MEGAPIXELS` | `36` per frame |
| `TRUTHLENS_MIN_FREE_DISK_MB` | `2048`: below this, files are refused |

There is no login, so keep the app on your own computer: see the [security audit](docs/M18_SECURITY_AUDIT.md).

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
