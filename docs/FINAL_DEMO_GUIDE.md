# Demo guide

About 6 minutes. Rehearsed in a browser on 29 December 2026, on a copy of the database.

## Before the demo

1. Connect to the internet, and check that `backend/.env` contains the Tavily and Google Fact Check keys. Never show this file on screen.
2. Start both parts:

   ```powershell
   cd backend;  .venv\Scripts\python -m uvicorn app.main:app --port 8010
   cd frontend; npm run dev
   ```

3. Open http://localhost:5173. The bottom left corner should say "API connected".
4. **Run every example once beforehand.** This loads the models and leaves a finished run to show if the network fails. In rehearsal, the first run with a photo and two claims took 42 seconds, and a video or audio file with one claim about 16 seconds.
5. After that, do not restart the backend. Models load again after a restart.

Your real database holds no investigations yet. The app adds to it and never deletes from it. Backups are in `storage/`.

## Files to prepare

Use files you have the right to show: one real photo, one AI-generated image, a short video, and a short recording of speech.

Try each claim beforehand. Some true claims end as "Not enough evidence to decide": "Angel Falls in Venezuela is the tallest waterfall in the world" did in rehearsal. These gave a clear result: "The Eiffel Tower was completed in 1899" and "Frederic Leighton was a French painter" (both contradicted).

## Script

| Step | Do | Say |
|---|---|---|
| 1 | New investigation: a photo, plus a true statement about it and "The Eiffel Tower was completed in 1899." | A real photo can carry a false claim, so we check both. |
| 2 | Show the investigation steps while it runs | Each agent has one job. If one fails, the others continue. |
| 3 | Open the finished example. Show the assessment and "Why this is uncertain" | It gives a level of support with reasons, not a made-up percentage. |
| 4 | Show findings, contradicting sources and a source link | Every source is real and linked. |
| 5 | Click a claim in the evidence graph | This shows how files, claims and sources connect. |
| 6 | Open the video example | It checks single frames. It does not look at motion or lip sync. |
| 7 | Open the audio example | It only says "flagged" or "inconclusive", never "genuine". |
| 8 | Download the report | The report works offline and lists its limits. |
| 9 | Open History and reopen the first investigation | Everything is saved. |

## If something goes wrong

| Problem | Do |
|---|---|
| No internet | Open the finished example. New runs end as "partial" and say why |
| Research is slow | Continue with the finished example |
| "Waiting to start" | Another investigation is still running. They run one at a time |
| "Cannot reach the TruthLens API" | Start the backend again. Unfinished runs continue by themselves |
| GPU busy or missing | Nothing. The app uses the CPU |

## Likely questions

- **How accurate is it?** The image detector flags 65.5% of AI images from Reddit and wrongly flags 10.9% of real ones. The claim engine got 43 of 50 right, but a person has not checked those labels. Other parts have no accuracy figure yet.
- **Did you train the models?** No. They are pretrained. We chose them by testing and set the cut-offs.
- **Is your fusion better than other methods?** We have not tested that yet.
- **Can it catch voice clones?** Not reliably. It missed all 40 modern neural voices in our check.

Do not call the video check "deepfake detection" without saying that it is frame-based.
