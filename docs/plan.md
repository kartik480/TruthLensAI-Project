# Implementation plan

| # | Milestone | Status |
|---|---|---|
| 1 | Project setup, upload API, initial dashboard | Done |
| 2 | Image detection pipeline | Done |
| 3 | Claim Intelligence Engine (text claims) | Done |
| 4 | Cross-modal Evidence Fusion (CEF), baselines, ablations | Next |
| 5 | Video and audio analysis | Not started |
| 6 | Evidence graph and LangGraph agents | Not started |
| 7 | Full dashboard and reports | Not started |
| 8 | Testing, research evaluation, deployment | Not started |

## Development machine (inspected 2026-12-22)

- Windows 11, 16 GB RAM, RTX 3050 Laptop 4 GB. CUDA works with PyTorch 2.11.0+cu128 in the system Python.
- C: has about 4 GB free. Models are stored under `storage/models`; use `pip --no-cache-dir`.
- Docker and ffmpeg are not installed. Video audio tracks (milestone 5) need ffmpeg.

## Decisions

- **One analysis worker thread**, so the 4 GB GPU never runs two images at once. Unfinished work resumes on restart.
- **`completed` means every image was analyzed.** Other content in the investigation is labelled as not analyzed.
- **Forensic signals never change the AI verdict**; on the test data they did not separate AI from real images.
- **SQLite for now.** PostgreSQL is a `TRUTHLENS_DATABASE_URL` change plus a driver; switch when pgvector is needed.
- **Redis deferred** until background jobs exist.
- **Port 8010**, because 8000 was already in use on this machine.
- **File type comes from the file signature**, not the name or MIME type. SHA-256 is recorded at upload.
- **Claims are checked without an LLM.** spaCy extracts verbatim sentences, rules classify them, an NLI model
  relates passages, and fixed rules give the outcome. Notes: [milestone-3-notes.md](milestone-3-notes.md).
- **Claim research runs on its own CPU worker**, separate from the GPU image worker.
