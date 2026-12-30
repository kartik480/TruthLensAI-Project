# TruthLens AI: full application test report

Tested 30 December 2026 on commit `9b21b9f`, for the project team. Testing only: nothing was fixed.

## Summary

**Overall: PARTIAL.** The software runs reliably, recovers from failures and protects its data. Its conclusions about claims are not reliable, and it uses almost all the memory this computer has free.

| Area | Result |
|---|---|
| Environment and repository | PASS, with too little free memory and disk space |
| Backend tests | PASS: 386 of 386 |
| Frontend tests, type check, build | PASS: 37 of 37, one size warning |
| File handling by the models | PARTIAL: a cut-off video and an altered file go unnoticed (B4, B5) |
| Accuracy of the models | NOT TESTED. Known weaknesses were seen again |
| Six agents and research | PARTIAL: the steps work, but claims are skipped or judged wrongly (B1, B2) |
| Cross-modal fusion | PARTIAL: everything is traceable, but the headline can mislead (B6) |
| Database and security, one local user | PASS, with one minor problem (B8) |
| End-to-end run | PASS for the workflow, FAIL for two of three claims |
| Performance | PARTIAL: fast, but close to running out of memory (B3) |

**How it was tested.** Live tests used the real backend, page, models and search services, with a separate storage folder. Files used in development tested *handling* only. No figure here is a measure of accuracy, and no independent benchmark was run.

## 1. Environment

| Item | Found | Result |
|---|---|---|
| Git | `main` at `9b21b9f`, same as GitHub. Five untracked documents and `.claude/`, left alone | PASS |
| Python, Node, npm | 3.11.15, 23.11.0, 10.9.2 | PASS |
| Backend packages | No conflicts, and pinned versions match `requirements.txt` | PASS |
| Frontend packages | All installed | PASS |
| Graphics | RTX 3050 Laptop, 4 GB, driver 616.56, PyTorch 2.11.0 with CUDA | PASS |
| Database | SQLite in `storage/`, integrity check `ok` | PASS |
| Models | All used models loaded from the local cache | PASS |
| Search services | Wikipedia, web search and fact-check all enabled | PASS |
| Memory | 16 GB, only 3.2 GB free at the start. The user's own Chrome held about 7.6 GB | PARTIAL |
| Disk | C: 7.8 GB free (99% full). D: 32 GB free | PARTIAL |

## 2. Backend

**386 passed. 0 failed, 0 skipped, 0 deselected.** Run in two parts: 38 reliability tests (107 s) and 348 others (84 s). Error lines in the log come from failures that the tests cause on purpose.

| Check | How | Result |
|---|---|---|
| Startup | Live, about 14 s | PASS |
| Orderly shutdown | Automated tests. Live servers were ended by force | PASS (automated) |
| Health, statistics, create, list, details | Live | PASS |
| Refusals: nothing given, too long, too many files, too large, wrong type, empty, broken JSON | Live: 422, 415 or 413 as intended. No record was left behind | PASS |
| SHA-256 at upload, unchanged file returned | Live | PASS |
| Unknown ids | Live: 404 | PASS |
| Same run started twice | Live: the second gets 409 | PASS |
| Cancel during a step | Live: run and investigation both "cancelled" | PASS |
| Backend killed during a run | Live: the run finished after the restart | PASS |
| Second server on the same storage | Live: refused with a clear message | PASS |
| Stored file deleted | Live: 404, and the next run is "partial" | PASS |
| Stored file altered | Live: not noticed | **FAIL (B5)** |
| Database locked | Live: works again afterwards, but see B8 | PARTIAL |
| Service timeouts, retries, partial failures | Automated tests, and live with all services unreachable | PASS |

## 3. Frontend

**37 passed in 5 files.** Type check: no errors. Production build: works, with a warning that the script is 827 kB (advice: 500 kB).
Dashboard, New investigation, Reports, the media pages and the menu have no automated tests of their own. They were checked in Chrome.

| Check in Chrome (widths 1440, 820 and 390) | Result |
|---|---|
| All 18 addresses opened, none scrolls sideways, no script errors | PASS |
| Dashboard, New investigation, Investigations, Reports | PASS |
| Overview, Compare evidence, Evidence graph, Sources, Files, Timeline | PASS |
| Live progress, and the page updates itself at the end | PASS |
| Refresh keeps the open view | PASS |
| Audio and video play in Files. All 15 pictures load | PASS |
| Damaged file, wrong type, six files: clear message on the page | PASS |
| Unknown investigation or run, backend offline: clear message, menu shows "API offline" | PASS |
| Start button disabled while the form is empty | PASS |
| Report download | PASS |
| Label "Inconclusive" with a matching explanation | PASS |
| Loading and empty states | PASS (automated, partly) |
| Research lab and Settings | Not built, and they say so. Not in the menu |
| Real phone, Firefox, Safari, screen reader | NOT TESTED |

**"Inconclusive":** for the invented claim, the page says that one passage takes a side but was not counted, because its publisher is not recognised. The database confirms this: one contradicting passage, from a cycling blog.

The requested names map to the app like this: Contradiction Explorer is "Compare evidence", Media Viewer is "Files", Provenance is part of "Files" and "Overview", Report Builder is "Reports" with the download.

## 4. Models

Weights, cut-offs and calibration were not changed. **These detectors do not reliably identify modern deepfakes or cloned voices.**

### Images

| Input | Outcome | Result |
|---|---|---|
| 6 real development photos and the camel photo | 5 not AI, 2 inconclusive, 0 flagged | Handling PASS |
| 6 AI development images and the demo AI image | 4 flagged, 1 inconclusive, **2 cleared** | Handling PASS, known weakness |
| Rotated, grey, transparent, CMYK, palette, animated WebP | Same verdict as the original | PASS |
| Blank, 1x1, 6000x20, 16-bit grey | Not scored | PASS |
| Noise | Inconclusive | PASS |
| Cut JPEG, cut PNG, only a header | Refused, 422 | PASS |
| 60 megapixels | Refused, 413 | PASS |
| GIF, BMP, TIFF, SVG | Refused, 415 | PASS |

The page shows a score out of 100, says that it is not a probability, and names the error rates found in development.

**Picture and claim:** for the camel photo, "asdf qwer" and "This photo does not show a camel" were both "related" (B7).

### Sound

| Input | Outcome | Result |
|---|---|---|
| 4 genuine development clips. `speech.wav` is the same file as the first | All inconclusive | Handling PASS |
| 4 modern AI voices | **All missed**, inconclusive | Handling PASS, known weakness |
| 4 older computer voices | 1 flagged, 3 inconclusive | Handling PASS, known weakness |
| Silence, 0.2 seconds | Not scored | PASS |
| White noise, tone | Inconclusive, with a note that such scores have no meaning | PASS |
| Empty WAV, random data as MP3 | Refused, 422 | PASS |
| AIFF, AMR | Refused, 415 | PASS |
| WAV cut in half | Accepted as a shorter recording | PASS |

### Video

| Input | Outcome | Result |
|---|---|---|
| Demo video | 12 frames spread evenly, sound analysed separately | PASS |
| Without sound, with a tone, one frame, black | Handled, black not scored | PASS |
| AI still turned into a video | 12 of 12 frames flagged | PASS |
| Cut MP4, only a header, sound only | Refused, 422 | PASS |
| MPEG-TS | Refused, 415 | PASS |
| **WebM cut in half** | Accepted. 5 of 12 frames read, full length shown, "no strong sign", no warning | **FAIL (B4)** |
| Damaged in the middle | Accepted. 1 of 3.7 seconds of sound was lost without a warning | **FAIL (B4)** |
| Faces | No test file contained a face | NOT TESTED live |
| Face swaps, lip sync | Not built, and the app says so | NOT TESTED |

## 5. Six agents and research

| Agent | Live result | Time |
|---|---|---|
| Claim Verification | Completed, but dropped a true and checkable claim (B1) | 2.4 s |
| Image Analysis (all media) | Completed, 3 of 3 files | 19.9 s |
| Source Research | Completed, 18 sources from live services | 23.2 s |
| Provenance | Completed, 3 of 3 files | 0.1 s |
| Evidence Reasoning | Completed | under 0.1 s |
| Report Generation | Completed | under 0.1 s |

| Check | Result |
|---|---|
| Steps that are not needed are skipped with a reason | PASS |
| **All search services unreachable:** 2 attempts, run "partial", claim "inconclusive" and marked incomplete, 0 sources. The failure did not become evidence | PASS |
| A failed step leaves the others standing | PASS |
| Timeouts, retry limits, invalid answers | PASS (automated) |
| Repeated sources are grouped and counted once | PASS |
| Second run reuses finished research: 14 s, no new sources, same outcomes | PASS |
| Search keys in logs, database, saved run or report | PASS: none found |
| Quality of the conclusions | **FAIL (B1, B2)** |

## 6. Cross-modal fusion

| Case | Headline | Result |
|---|---|---|
| Text only: supported, contradicted, inconclusive | Supported, contradicted, not enough evidence | PASS |
| Research unfinished | Not enough evidence, even if a side was found | PASS |
| Picture fits, claim supported | Supported | PASS |
| Picture does not fit | Possibly out of context | PASS |
| AI picture, claim supported | Media looks AI-generated. The text does not mention the supported claim | PARTIAL (B6) |
| Sound and claim | Supported, level lowered because the voice check found nothing | PASS |
| Video, claim inconclusive | Not enough evidence | PASS |
| Three media types and three claims | Completed live | PASS |
| All media checks failed, claim supported | "Supported, no media concern was found" | PARTIAL (B6) |
| 5 claims supported, 1 contradicted | "The evidence conflicts" | PARTIAL (B6) |
| 1 claim supported, 1 inconclusive | "Sources support the claim" | PARTIAL (B6) |

- **Traceability, PASS:** all 53 records of the live run match stored rows, and quoted passages match word for word. All 50 relations name existing records, except two that only say that speech is not compared with claims.
- **Missing evidence, PASS:** it was never read as contradiction, in these cases or live.
- **Repeated evidence, PASS:** passages from one publisher and results from one model are marked as not independent.

These cases were run directly against the fusion rules, except the live one.

## 7. Database and security

| Check | Result |
|---|---|
| Integrity and references of the test, app and evaluation databases | PASS |
| Saved run identical after a restart | PASS |
| Path tricks in addresses and file names | PASS: 404, or the name is cleaned |
| `.env` and database through the development server, 5 attempts | PASS: refused |
| Requests from other websites, unknown host names | PASS: 403 and 400, no CORS permission |
| More than 60 posts a minute | PASS: 429 |
| Script in a file name, report without scripts | PASS |
| Error messages reveal no paths or keys | PASS |
| Listening only on this computer | PASS |
| Login and separate users | **None.** Anyone who can reach the app can read every investigation and report. Acceptable on one computer, BLOCKED for hosting |

## 8. End-to-end run

**Test input, not real-world evidence:** `camel.jpg`, `speech.wav`, `waterfall.webm` and three sentences:

| Claim | Expected | App | Result |
|---|---|---|---|
| Camels store fat in their humps. (true) | Supported | "Not suitable for factual verification", never researched | **FAIL (B1)** |
| The Eiffel Tower is located in Berlin. (false) | Contradicted | "Mixed or conflicting evidence" | **FAIL (B2)** |
| The mayor of Larkfen opened a bicycle museum in Larkfen on 4 March 2019. (invented) | Inconclusive | Inconclusive | PASS |

All 15 requested steps were carried out through the page or its API: PASS. The run took 46 seconds. After the forced restart, the saved run was identical, and the page and report still opened.

## 9. Performance

| Measure | Value |
|---|---|
| Full run with three files and two researched claims | 46 s |
| Second run | 14 s |
| First picture after a start, later pictures | About 22 s, then mostly under 1 s |
| Simple requests | 3 to 5 ms median, 8 ms at most |
| Backend memory in use, highest | 3.6 GB |
| Graphics memory, highest | 2.0 of 4 GB |
| Processor, highest | 78% |
| **Free memory, lowest** | **0.36 GB** |
| **Memory Windows could still hand out, lowest** | **0.37 GB** |
| Free space on C:, lowest | 5.3 GB, because Windows enlarged its page file. It recovered to 8.0 GB |

No large files, long videos or parallel users were tested live.

## 10. Failed, skipped and not tested

- **Automated tests:** none failed, none skipped.
- **Live failures:** B1, B2, B4 and B5. Partial: B3, B6, B7, B8.
- **Not tested:** accuracy of any model, faces, manipulated video, a signed Content Credentials file (automated only), files near the size limits (automated only), full disk (automated only), PostgreSQL, other browsers, real phones, several users.
- **Blocked:** hosting (no login), independent accuracy (no independent data).

## 11 to 14. Known bugs, how to repeat them, severity and fixes

| # | Severity | Problem | How to repeat | Cause | Recommended fix |
|---|---|---|---|---|---|
| B1 | **High**, new | Some plain facts are called "not suitable for factual verification" and never researched. 3 of 30 simple test sentences: camels and humps, "Volcanoes release carbon dioxide.", "5G towers spread coronavirus." | Enter one of them as a claim | The small language model reads the verb as a noun, so [extract.py](../backend/app/services/claims/extract.py) says "not a complete statement" | When no verb is found in a sentence of 4 or more words, research it, or let the user choose. At least say "could not be read" instead of "not a checkable fact" |
| B2 | **High**, known | False claims come out as "mixed". Here one ironic sentence ("They've taken down the Eiffel Tower in Berlin") and an entry about a replica outweighed ten passages against | Claim: "The Eiffel Tower is located in Berlin." Search results change, so it may differ | The stance model misreads passages, and one passage from a strong source, such as a news agency, is enough to turn a contradicted claim into "mixed" ([reason.py](../backend/app/services/claims/reason.py)) | The rules tried in M12 address this, but need reviewed labels first (M11) |
| B3 | **High** on this computer, known | A run leaves almost no free memory. If C: fills up, the backend may fail to start | Run the test above with a browser and editor open | About 3.6 GB for the backend on a computer that is already full | Now: close other programs and free 15 GB on C:. Later: unload models that are not in use |
| B4 | Medium, known | A cut-off or damaged video is accepted without a warning, and shown with its full length | Upload the first half of `waterfall.webm` | [frames.py](../backend/app/models/video/frames.py) does not report how many planned frames were read | Show "5 of 12 planned frames could be read" and lower the result to inconclusive |
| B5 | Medium, new | If a stored file changes later, the page still says that it matches the recorded SHA-256, and a new run does not notice | In a test storage folder, change a stored file, then run again | The fingerprint is only compared once, during the first analysis ([analysis.py](../backend/app/services/analysis.py)) | Compare it again in the Provenance step, and add the time of the check to the sentence |
| B6 | Medium, partly known | One headline for all claims can mislead, see section 6 | 5 supported claims and 1 contradicted | [fusion.py](../backend/app/cef/fusion.py) merges all claims into one label | Show one result per claim. In the text, name supported claims and failed media checks |
| B7 | Medium, known | Picture matching accepts nonsense and ignores "not" | Compare `camel.jpg` with "asdf qwer" | Low cut-offs, and the model does not understand negation | New cut-offs from reviewed pairs. Until then, state the limit beside the result |
| B8 | Low, new | While another program locks the database, a request waits 43 s and then gets a bare "Internal Server Error" | Hold an exclusive lock on a test database | No handler for a busy database | Answer 503 with "The database is busy. Try again" |
| B9 | Low, known | The page's script is 827 kB | Production build | Everything is in one file | Load the graph and charts only when needed |
| B10 | Low, known | Investigations cannot be deleted | DELETE gives 405 | Not built | Add deletion |
| B11 | Low, new | The dashboard calls development figures "Benchmark images", although no independent benchmark exists | Open the dashboard, Model performance | Name in `calibration.json` | Call them "Development images" |

Fixes for B2, B6 and B7 change results or cut-offs, and so do B1 and B4 in part. They need approval and a comparison before and after.

## 15. Readiness

| Use | Assessment |
|---|---|
| Demonstration on this computer | **Ready with care.** Use claims tried beforehand, close other programs, and explain that the result supports a human investigator |
| Everyday use by one person | **Partial.** Every outcome needs a person to read the sources |
| Decisions based on the verdict alone | **Not ready** |
| Hosting for several users | **Blocked:** no login or separation of users |
| Claims about accuracy | **Blocked:** no independent test exists |

**Suggested order:** B1, B5, B4 and B8 are small. B6 comes next. B2 and B7 need reviewed labels first.

## What was protected

All 374 data and research files and `.env` have the same fingerprints as before the tests. No application code, model, cut-off, database, reviewer file or research result was changed, and nothing was committed. The test storage and logs are in `D:\TruthLensAI-Audit-work` (290 MB) and can be deleted. The live tests used a few searches from the Tavily quota.
