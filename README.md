# TruthLens AI

Multimodal misinformation and deepfake investigation platform.

**Live demo: https://truthlens-ai-rosy-nu.vercel.app** (read-only: it shows saved results, and new investigations need the app on
your own computer)

**Video:** [5-minute demo](video/TruthLensAI-demo.mp4), narrated by a computer voice, with [subtitles](video/TruthLensAI-demo.srt)

**Status: complete (hackathon version, 30 December 2026).** The full workflow is built, tested and working. Upload images, video or
audio, add a claim, and the app checks each item, researches the claim in real sources, combines the findings and builds a downloadable report.

**It supports a human investigator and does not replace one.** Its conclusions can be wrong, so read the sources behind them.

## What it does

- **Images:** AI-image check, metadata, Content Credentials, and whether the picture fits the claim.
- **Video:** 12 sampled frames and the sound are checked. Motion, face swaps and lip sync are not.
- **Audio:** sound measurements and a synthetic-voice check, which missed all 40 modern AI voices tested.
- **Claims:** finds checkable statements, researches them in Wikipedia, web search and fact-check services, and shows the passages for and against.
- **Six agents:** claims, media analysis, source research, provenance, evidence reasoning and report. If one fails, the others' results stay.
- **Workspace:** overview, evidence comparison, evidence graph, sources, files, timeline and a downloadable report.

## Test results (30 December 2026)

| Check | Result |
|---|---|
| Backend tests | 386 of 386 passed |
| Frontend tests | 37 of 37 passed |
| Type check and production build | Passed, with a warning about script size |
| Full run with three files and three claims | The workflow completed in 46 seconds. Two of the three claim results were wrong |

These tests show that the software works, not how accurate its conclusions are. Known problems and suggested fixes:
[full application test report](docs/FULL_APPLICATION_TEST_REPORT.md).

## Documents

- **Results:** [evaluation summary](research/FINAL_EVALUATION_SUMMARY.md), [research report](research/FINAL_RESEARCH_REPORT.md),
  [reproducibility](research/REPRODUCIBILITY_AND_EVIDENCE_REPORT.md), [completion report](docs/FINAL_COMPLETION_REPORT.md)
- **Design:** [final architecture](docs/FINAL_SYSTEM_ARCHITECTURE.md), [agents](docs/M17_AGENT_RELIABILITY.md),
  [media checks](docs/M15_MEDIA_FORENSICS.md), [evidence fusion](docs/M16_CROSS_MODAL_FUSION.md), [workspace](docs/M20_INVESTIGATION_WORKSPACE.md)
- **Demo:** [demo guide](docs/FINAL_DEMO_GUIDE.md), [submission readiness](docs/FINAL_SUBMISSION_READINESS_REPORT.md)
- **Rights:** [credits](docs/ATTRIBUTION.md), [licence audit](research/MODEL_AND_DEPENDENCY_LICENSE_AUDIT.md)
- **Planning notes and earlier test audit** (29 December 2026, partly out of date): [evidence review](docs/M11_EVIDENCE_DESIGN.md),
  [label review](docs/M11_REVIEW_DESIGN.md), [roadmap](docs/NEXT_PHASE_PLAN.md), [milestones audit](docs/REMAINING_MILESTONES_AUDIT.md),
  [test audit](docs/TEST_AUDIT_REPORT.md)

Measured accuracy and limits: [research/README.md](research/README.md). API: [docs/api.md](docs/api.md).
Early development log: [PROGRESS.md](PROGRESS.md).

## Provisional claim evaluation (2026-12-28)

**AI-checked, not human-validated.** No person has approved the 50 expected labels yet, so these are not final accuracy figures.

| | Correct |
|---|---|
| All claims | 43 of 50 (86%) |
| Claims the engine researched | 35 of 42 (83.3%) |

The other 8 claims are opinions, predictions and a question, which are not researched. The set is small and mostly famous facts,
so expect lower accuracy on real posts. Errors and limits: [evaluation report](research/results/provisional_evaluation_report.md).

## Future work

These are not part of the hackathon version:

- **Human review:** two people label the 50 claims and their passages, following the [human review guide](research/HUMAN_REVIEW_GUIDE.md).
- **Independent accuracy test:** the [protocol](docs/M19_INDEPENDENT_BENCHMARK_PROTOCOL.md) and tool are ready. No benchmark has been run.
- **Known problems:** the fixes suggested in the [test report](docs/FULL_APPLICATION_TEST_REPORT.md).
- **Hosting for several users:** needs a login first.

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
