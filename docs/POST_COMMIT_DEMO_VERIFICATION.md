# Post-commit demo verification

29 December 2026, commit `1cda993cf1f21450bb0e5b4c117e8152a916af48`. For the demo team.

**The demo works.** Image, video and audio investigations all ran from upload to report in a real browser. No code, Git history or real database was changed. Start the app with the commands below, which also keep it fast if the internet fails.

## Start the app

Use two PowerShell windows on a computer that is already set up and has run each example once.

```powershell
# Window 1
cd "D:\TruthLensAI(Project)\backend"
$env:HF_HUB_OFFLINE = "1"
.venv\Scripts\python -m uvicorn app.main:app --port 8010
```

```powershell
# Window 2
cd "D:\TruthLensAI(Project)\frontend"
npm run dev
```

Open **http://localhost:5173**. `http://127.0.0.1:5173` did not work. The bottom left corner should say "API connected".

`HF_HUB_OFFLINE` stops the model library from contacting Hugging Face. Research still uses the internet. **Leave this line out until every model has been downloaded**, or the missing ones cannot download.

## Results

| Check | Result |
|---|---|
| **Git** | |
| Branch `main`, HEAD is the expected commit | VERIFIED |
| Working tree | VERIFIED. No tracked file changed. Only `.claude/` (local settings) was untracked before this report was added |
| HEAD matches GitHub | VERIFIED against the last known remote state. Not fetched again |
| **Startup** | |
| Backend and frontend, with the PowerShell commands above | VERIFIED. Both ready in about 14 s |
| Health, statistics, model and API documentation pages | VERIFIED |
| Startup errors in the logs | VERIFIED. None |
| API keys in the logs or the downloaded report | VERIFIED. None found |
| **Browser workflow** | |
| Dashboard, before and after investigations | VERIFIED |
| Image with two claims: analysis, research, combined assessment | VERIFIED |
| Evidence graph: opens, and selecting a claim shows its links | VERIFIED |
| Report download | VERIFIED. One HTML file, 26 KB, with no outside files needed |
| Reopen a saved investigation from History | VERIFIED |
| Saved investigations after a backend restart | VERIFIED |
| Video with a claim | VERIFIED |
| Audio with a claim | VERIFIED |
| AI-generated image without a claim | VERIFIED that it runs. Result: inconclusive (69%), not flagged |
| No internet | VERIFIED. The run ends as "partial", says a provider failed and invents no sources |
| Browser console | VERIFIED clean, except one warning. See "Problems found" |
| **Not tested** | |
| Fresh installation or a different computer | NOT TESTED |
| Wi-Fi switched off for real (outside connections were blocked for the backend instead) | NOT TESTED |
| One provider failing while the others work | NOT TESTED in the browser |
| Browsers other than Chrome, and the projector | NOT TESTED |

No check failed.

## What each example showed

| Example | Assessment | Same in every online run? |
|---|---|---|
| Camel photo: "This photo shows a dromedary camel. The Eiffel Tower was completed in 1899." | Sources contradict the claim (24 sources) | Yes, 3 runs |
| Waterfall video: "Angel Falls in Venezuela is the tallest waterfall in the world." | Not enough evidence to decide (13 sources) | Yes, 2 runs |
| Speech recording: "Frederic Leighton was a French painter." | Sources contradict the claim (12 sources) | Yes, 2 runs |

The camel statement itself ends as "inconclusive". The assessment comes from the false Eiffel Tower date.

## Timings

Seconds from "Start investigation" to the finished report. RTX 3050 laptop, live sources, one run at a time.

| Example | Without `HF_HUB_OFFLINE` | With `HF_HUB_OFFLINE=1` |
|---|---|---|
| Photo with two claims, first run after a start | 43.3 | 35.1 |
| Same photo again | 58.2 | Not run |
| Video with one claim | 18.8 | 43.1 |
| Audio with one claim | 26.3 | 9.4 |
| AI image, no claim | 1.9 | Not run |
| Photo with one claim, no internet | **136.0** | **26.3** |

Online times varied a lot, and almost all of that time was source research. **Allow up to a minute per example.** These single runs do not show that the setting makes online runs faster. The no-internet difference has a known cause: the model library kept retrying Hugging Face for models already on disk.

## Problems found

None blocks the demo. None was fixed, because this was a check only.

1. **Slow without internet:** 136 s unless `HF_HUB_OFFLINE=1` is set.
2. **"Completed" can mislead:** after a partial run, the investigation page still shows "Completed" at the top, because that label covers only the files. The step list shows a warning, and Reports says "Some steps did not finish".
3. **Console warning on a retried step:** two list items share a key (`frontend/src/components/RunReport.tsx`, line 32). The finished page looked correct.
4. **Demo guide timings are too optimistic:** it says 42 s and about 16 s. Use the table above.

## Setting up another computer

Checked by reading the instructions, not by installing.

| Item | Finding |
|---|---|
| Python | The README says 3.11 to 3.13 and uses `py -3.13`. **This project has only been run on Windows with 3.11.15.** If 3.13 is not installed, that command fails. Use `py -3.11` |
| Node | 22.22 or newer. Use a 22.x or 24.x release. This laptop runs 23.11, which two test tools do not officially support, though the app and tests work |
| Packages | Backend versions are fixed in `requirements.txt`, and the PyTorch files for Python 3.11 to 3.13 are still online. The frontend has a lock file |
| Models | Download by themselves on first use, about 3.3 GB by the README's sizes. The first runs will be slow and need internet |
| Keys | `backend/.env` is not in Git. Copy `.env.example` and add the Tavily and Google Fact Check keys. Without them the app runs, but Wikipedia alone cannot reach "supported" or "contradicted" |
| Database | Created automatically on first start |
| GPU | Optional. The app uses the CPU if there is none |
| Drive | The README sets the temporary folder to `D:\TruthLensAI\tmp`. Change it if there is no D: drive |

**Missing from the README:** a list of common startup problems. The main ones:

| Problem | Do |
|---|---|
| "Port 5173 is already in use" or an address error on 8010 | Close the older window that is still running the app |
| "Cannot reach the TruthLens API" | Start window 1 |
| `npm` is blocked by the script policy | Use `npm.cmd run dev` |
| A model cannot be found | Remove `HF_HUB_OFFLINE`, connect to the internet and run the example once |
| Everything ends as "inconclusive" | Check that both keys are in `backend/.env` |

`docs/handoff.md` describes 23 December and is out of date: it says there is no remote repository and gives about 550 MB of models.

**Easiest option:** present on this laptop. Otherwise, set up the other one a day early and copy `storage/models` to avoid the download.

## Known limits to mention

- The claim result (43 of 50) is provisional. No person has checked the labels.
- The voice check missed all 40 modern AI voices tested.
- **Speech is not turned into text.** The claim is typed in and is not compared with what the recording or video says.
- The video check looks at single frames, not motion or lip sync.
- The fusion rules have never been measured for accuracy.

## Still to do by hand

1. Run the three examples on the presentation laptop shortly before the demo, and leave the app running. The real database holds no investigations, so without this there is nothing to fall back on.
2. Copy the demo files to an easy place. They are not in the repository.
3. Practise once on the projector.
4. Credit the seven models in the submission.
5. Decide whether to commit this report.

This check used a separate temporary database. The checksum of the real one did not change.
