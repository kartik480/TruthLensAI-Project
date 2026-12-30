# TruthLens AI test audit

Tested 29 December 2026 on commit `fd3342f`. Testing only: no source, dataset, live database or Git history was changed. Live checks ran on separate servers with temporary databases.

**Result:** the software is stable, and its error handling is good. Its claim conclusions are not reliable enough yet, and it needs more memory than this computer usually has free.

These are small checks, not an accuracy evaluation. Nothing here validates a model.

## Failures

| # | Severity | What is wrong | Evidence | Files | Recommended correction |
|---|---|---|---|---|---|
| F1 | High | Clear claims are rated "mixed", because the stance model reads unrelated or loosely related text as contradiction, or a quotation as support. One wrongly read passage from a strong source is enough to cancel the correct sources | 3 of 7 clear factual claims came out "mixed" (table under Test 6) | `backend/app/services/claims/reason.py`, `backend/app/services/claims/pipeline.py` | Test on human-reviewed labels first. Then ignore headings and passages about a different event, and require the same amount of evidence from both sides before "mixed" |
| F2 | High | One investigation needs about 7 GB of memory. With other programs open, Windows enlarged its page file and free space on C: fell from 9.5 GB to 0.6 GB. With C: full, the backend cannot start (`WinError 1455`) | Measured per model under Test 3. The first test run failed this way | `backend/app/models/image/understanding.py`, `backend/app/models/audio/speech.py`, `backend/app/models/text/nlp.py` | Now: close the Android emulator and keep at least 15 GB free on C:. Later: unload models that are not in use |
| F3 | High | The overall result mixes all claims together. Five supported claims and one contradicted claim give "The evidence conflicts", support none | Direct call to the fusion code | `backend/app/cef/fusion.py` | Give one result per claim, and headline any contradicted claim |
| F4 | High if hosted, medium on one computer | No login. Requests sent by other websites are accepted, and so are unknown host names. A website open in the same browser could create investigations, and might be able to read them | Cross-site POST returned 201. A foreign `Host` header returned 200 | `backend/app/main.py` | Accept only `localhost` host names and origins. Add login before any hosting |
| F5 | Medium | Image-claim matching accepts nonsense and ignores negation | With the camel photo, "asdf qwer" and "This photo does not show a camel" were both "related" | `backend/app/models/image/understanding.py`, `backend/app/models/image/match_cutoffs.json` | Set the cut-offs again using human-reviewed pairs that include nonsense and negated text |
| F6 | Medium | Ordinary edits can make a real photo look AI-generated, and pasted AI areas are not detected | Stronger colour: 2 of 6 real photos flagged. Pasted AI area: 0 of 6 flagged | `backend/app/models/image/detector.py` | Show this limit beside the result. Add a manipulation check (M12) |
| F7 | Medium | The synthetic voice check misses neural voices | 0 of 40 flagged | `backend/app/models/audio/speech.py` | Keep the prototype label. Replace the model in M14 |
| F8 | Low | A cut-off video is accepted without a warning | Half of `waterfall.webm`: 5 of 12 frames read, full duration shown | `backend/app/models/video/frames.py` | Say how many of the planned frames could be read |
| F9 | Low | Investigations cannot be deleted | DELETE returned 405 | `backend/app/api/investigations.py` | Add deletion (M18) |
| F10 | Low | The face finder can mark things that are not faces | 1 of 6 boxes viewed was on a flower | `backend/app/models/video/frames.py` | State this limit. Faces do not affect the assessment |

## Results by test

### Test 1: Automated tests

| Check | Status | Evidence |
|---|---|---|
| Backend tests | Pass | 131 passed in 43.5 s. An earlier run failed to load because C: was full (F2) |
| Frontend tests | Pass | 13 passed |
| TypeScript | Pass | No errors |
| Production build | Pass, 1 warning | The JavaScript file is 791 kB, above the 500 kB advice |

### Test 2: Backend API

| Check | Status | Evidence |
|---|---|---|
| Routes | Pass | All 25 listed. The main ones were called |
| Health, statistics, create, list, details, reports | Pass | Correct codes and content |
| Invalid input, unsupported types, oversized files | Pass | 20 refusals with the expected 413, 415 or 422, including a 900-megapixel image. Nothing was left on disk |
| Unknown ids | Pass | 404 on all 13 routes tried |

### Test 3: Images

| Check | Status | Evidence |
|---|---|---|
| Real photos (20) | Working, with known errors | 15 not AI, 3 inconclusive, 2 wrongly flagged |
| AI images (20) | Working, with known errors | 17 flagged, 3 inconclusive, 0 cleared |
| Edited real photos (24) | Partial | See F6 |
| Preprocessing | Pass | Rotated, grey, transparent, palette and CMYK versions gave similar scores. Tiny and blank images were not scored. A 16-bit grey image was also not scored |
| Processor-only mode | Pass | Same verdicts and scores as the graphics card |
| Switch after a graphics card error | Pass | Automated test with a simulated error |
| Image-claim match | Partial | See F5 |
| Unsupported conclusions | Fail | F1, F3 and F5. No result claimed that a photo is genuine |

Memory in use after loading each model in turn:

| Loaded | Total |
|---|---|
| PyTorch and app code | 1.5 GB |
| Image detector | 2.1 GB |
| Image-claim model | 5.0 GB |
| Voice model | 5.8 GB |
| Claim models | 6.8 GB (peak 7.0 GB) |

### Test 4: Video

| Check | Status | Evidence |
|---|---|---|
| Frame sampling | Pass | 12 evenly spaced frames from MP4, WebM, AVI, MKV and MOV |
| Timestamps | Pass | At most 0.2 s wrong on a test clip with a known clock |
| Saved frames and sound | Pass | Frames could be fetched again. Sound was analysed when present |
| AI-made still as video | Pass | 12 of 12 frames flagged |
| Faces | Partial | See F10 |
| Damaged files | Partial | Damaged MP4 and sound-only WebM refused with 422. For a cut-off WebM see F8 |
| Motion, lip sync, face swaps | Not built | The app says so |

### Test 5: Audio

| Sample | Flagged as synthetic | Inconclusive | Meaning |
|---|---|---|---|
| Genuine speech (40) | 0 | 40 | No false alarms, but the highest score was 0.81 against a cut-off of 0.85 |
| Older Windows voices (20) | 12 | 8 | 8 missed |
| Neural voices (40) | 0 | 40 | All missed |
| Noise, tone, chord, clicks, clipped sound (5) | 0 | 5 | Never called genuine |
| Silence, half a second (2) | not scored | not scored | Correct |

Sound measurements matched a known test tone. These recordings were used to set the cut-off, so this is not an independent test. **This is not a reliable detector of modern voice clones.**

### Test 6: Claims

| Claim | Expected | Result |
|---|---|---|
| The Eiffel Tower was completed in 1925 in Paris | contradicted | contradicted |
| Coffee causes cancer | contradicted or mixed | contradicted |
| Chandrayaan-3 landed near the Moon's south pole in August 2023 | supported | supported |
| Paris is the capital of France | supported | supported |
| The Eiffel Tower was completed in 1889 in Paris | supported | **mixed**: a PBS page saying it was "unveiled in 1889" was read as contradiction |
| Sydney is the capital of Australia | contradicted | **mixed**: a quotation of a politician was read as support |
| This photo shows the Chandrayaan-3 launch at Sriharikota on 14 July 2023 | launch facts supported | **mixed**: an ISRO page heading and a passage about a 2013 Mars mission were read as contradiction |
| A Pune bakery sold 4000 croissants on 3 March 2024 | inconclusive | inconclusive |
| One opinion and one prediction | not verifiable | not verifiable |

The Chandrayaan-3 launch claim was read from the live database; the others were run for this audit. No claim with a genuinely mixed answer was tested live. The automated tests cover that rule.

| Check | Status | Evidence |
|---|---|---|
| Sources are real | Pass | 112 pages checked: 88 opened, 22 refused automated visits, 1 timed out, 1 has since been removed |
| Quotes are real | Pass | 15 of 16 Wikipedia passages checked matched word for word. The other had an added heading from the web search copy |
| Dates | Partial | 72 of 319 passages have a date. Missing dates are not filled in. Wikipedia dates are the last edit |
| Independence | Pass | Copies and the same publisher are grouped. Grouping can also join separate publishers with similar wording |
| Relevance | Fail | See F1 |
| Provider failure, missing keys | Pass | Reported as partial, with the missing services named. No conclusion was drawn |

### Test 7: Fusion and agents

| Check | Status | Evidence |
|---|---|---|
| 16 fusion combinations | Partial | All match the written rules, but the rules cause F3. A true claim with an AI image is headlined only as a media concern |
| Step order, skipped steps, reuse of research | Pass | Correct in 6 full runs |
| Timeouts and retry | Pass | Tried twice, then "partial" with a report |
| Citations and graph | Pass | Every cited address is stored, and every graph line joins real items |
| Agents never invent text | Pass by code review | They use fixed rules, with no language model |

### Test 8: Persistence and security

| Check | Status | Evidence |
|---|---|---|
| Recovery after a crash | Pass | The server was killed during a run. Both the run and its research resumed and finished, with all 53 test investigations kept |
| Duplicate files | Pass | Shown as seen before |
| Double starts | Pass | 8 starts at once created 1 run |
| File names and path traversal | Pass | 5 hostile names and 5 hostile addresses |
| Script injection in reports | Pass | Escaped |
| Secrets | Pass | API keys are not in Git history, tracked files, logs or the frontend build |
| Frontend packages | Pass | No known vulnerabilities (`npm audit`) |
| Python packages | Not tested | No audit tool is installed |
| Access control | Fail | See F4 |

### Test 9: Frontend

The production build was tested in Chrome.

| Check | Status | Evidence |
|---|---|---|
| All 13 page types | Pass | No console errors. Research lab and Settings say "Not built yet" and are not in the menu |
| Create, progress, result, download | Pass | Completed with a real upload |
| Empty, partial, refused file, backend off | Pass | Clear messages |
| Failed run without a report | Not tested in the browser | |
| Loading state | Not tested separately | |
| Phone width | Pass | No sideways scrolling on 6 pages |
| Other browsers, screen readers | Not tested | |

## Feature status

- **Working:** uploads and validation, storage, crash recovery, image AI check within its measured limits, frame sampling, sound measurements, source retrieval, reports, evidence graph, history, processor-only mode.
- **Partially working:** claim outcomes (F1), overall assessment (F3), image-claim match (F5), video check, face finding, publication dates.
- **Broken for its purpose:** detection of modern synthetic voices (F7). Running with little free memory (F2).
- **Missing:** login, deletion, database migrations, automatic tests on GitHub, edit detection that affects the result, motion and lip-sync checks, comparison of video or audio with a claim, Settings and Research lab pages.

## Built but not scientifically validated

- Fusion rules and support levels.
- The 0.7 stance, 0.35 relevance and 0.9 duplicate thresholds.
- Image-claim cut-offs, which were set on captions no person had reviewed.
- Video verdicts, whose cut-offs come from still images.
- The 0.85 voice cut-off, which was set on the same recordings used above.
- The image detector's figures come from one benchmark, OpenFakeTiny. They may not hold for other images.

No made-up accuracy or confidence figures were found. The app shows no combined confidence percentage.

## Needs human validation

- 50 claim labels, 11 of them uncertain.
- 120 image candidates, 41 of them flagged for a decision.
- Image-claim pairs, which do not exist yet.
- Whether each source passage really supports or contradicts its claim. This is needed to fix F1.

## Readiness

| Use | Ready? |
|---|---|
| Supervised demo with prepared examples | Yes, once memory and C: space are freed (F2) |
| Open questions from an audience | Risky. True claims can come out as "conflicts" (F1) |
| Real investigations | Only as a research aid, with a person reading every source |
| Hosting for others | No (F4) |

**Recommended next milestone: M11, human-reviewed labels**, adding a check of each passage's stance. F1 is the most important fault, and it cannot be fixed safely without trusted labels to measure against. F2, F3 and F4 are small enough to fix alongside it.
