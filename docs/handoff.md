# Handoff: continuing on the gaming laptop

> **Historical notes from 2026-12-23.** Setup was corrected on 2026-12-29. For current setup, launch commands and troubleshooting, use the [README](../README.md).

State on 2026-12-23: milestone 3 (claim engine) is committed on `main`; milestone 2 is tag `milestone-2`.
Details: [milestone-3-notes.md](milestone-3-notes.md), [architecture.md](architecture.md), [api.md](api.md).

## Move the work

The repository has no remote. Copy it with a bundle (this keeps history and tags):

```powershell
# old laptop
git bundle create D:\truthlens-milestone-3.bundle --all
# new laptop
git clone D:\path\to\truthlens-milestone-3.bundle TruthLensAI
```

Not in git, so recreate or copy by hand: `backend/.env` (API keys), `storage/` (database, uploads, model cache).

## Setup

Python 3.11 (the tested version on Windows), Node 22.22 or newer (react-router 8 needs it), an NVIDIA driver for CUDA 12.8.

```powershell
cd backend
py -3.11 -m venv .venv
.venv\Scripts\python -m pip install --no-cache-dir -r requirements.txt
copy .env.example .env      # add TRUTHLENS_TAVILY_API_KEY and TRUTHLENS_GOOGLE_FACTCHECK_API_KEY
.venv\Scripts\python -c "import torch; print(torch.cuda.is_available())"   # expect True
cd ..\frontend
npm install
```

If the system drive is small, set `$env:TMP` and `$env:TEMP` to a folder on the larger drive before `pip install`.
Models download on first use into `storage/models` (about 3.3 GB in total).

## Check it works

```powershell
cd backend;  .venv\Scripts\python -m pytest            # includes the real-model tests once weights are downloaded
cd frontend; npm test; npm run build
```

Last results on the old laptop (no GPU, real-model tests excluded): backend 63 passed, frontend 5 passed, build passed.
The real image detector test has never run on the old laptop: its weights were not downloaded.

## Pending work

1. **Measure speed.** The old laptop had 3.5 GB RAM and no GPU: one claim took 142 s, mostly NLI on a swapping CPU.
   Time one research run here. The NLI model is on the CPU on purpose (`app/models/text/nlp.py`); moving it to the
   GPU is a one-line change if the 4 GB VRAM budget allows it next to the image detector.
2. **Check the evaluation labels.** `research/claim_eval.csv` has 50 claims with draft labels, `human_checked = no`.
   Verify each label, add verified source URLs (only 8 rows have one), then set `human_checked` to `yes`.
3. **Run the evaluation** with the backend running and keys configured (about 80 Tavily searches):
   `backend\.venv\Scripts\python research\experiments\eval_claims.py --out research\results\claim_eval.json`.
   Report accuracy, false-supported and false-contradicted rates in `research/README.md`.
   Without keys, Wikipedia alone cannot reach supported or contradicted, so the scores will mostly be "inconclusive".
4. **Test Tavily and Google Fact Check live.** Their parsing is only tested against fakes.
5. Then milestone 4 (Cross-modal Evidence Fusion): see the last section of milestone-3-notes.md.

## Known limits

- English only; spaCy's small model makes entity mistakes.
- Classification is rule-based: past-tense "could"/"would" reads as speculation; reported past predictions count as predictions.
- Stance threshold (0.7) is uncalibrated; numbers are not compared exactly. `confidence` is always null.
- Wikipedia is one publisher, so alone it always gives "inconclusive". Wikimedia refuses httpx, so that provider uses urllib.
- Source tiers are a hand-made domain list.
- Tables are created by `create_all`; add Alembic before changing an existing table.
- No authentication: keep the API on 127.0.0.1.
- `npm install` warns that Node 22.20 is below react-router's minimum 22.22.
