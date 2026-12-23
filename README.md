# TruthLens AI

Multimodal misinformation and deepfake investigation platform.

**Status: milestone 2 of 8.** Uploaded images are analyzed with a real AI-generation detector plus
metadata, integrity and forensic checks. Claims, video and audio are stored but not analyzed yet.
Measured accuracy and limits: [research/README.md](research/README.md). Roadmap: [docs/plan.md](docs/plan.md).

## Setup

Requires Python 3.11 and Node 22.12 or newer.

```powershell
cd backend
py -V:Astral/CPython3.11.15 -m venv .venv   # or any Python 3.11
.venv\Scripts\python -m pip install -r requirements.txt
cd ..\frontend
npm install
```

The first image analysis downloads the detector (87 MB) into `storage/models`. It runs on an NVIDIA GPU
when available and on the CPU otherwise.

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
cd frontend; npm run build
```

## Configuration

Set in `backend/.env` or the environment:

| Variable | Default |
|---|---|
| `TRUTHLENS_STORAGE_DIR` | `storage/` |
| `TRUTHLENS_MODELS_DIR` | `storage/models/` |
| `TRUTHLENS_DATABASE_URL` | SQLite file in the storage folder |

The API has no authentication. Keep it bound to 127.0.0.1.
