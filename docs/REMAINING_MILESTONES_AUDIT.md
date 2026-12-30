# Remaining milestones audit: M11 to M20

29 December 2026, commit `fd3342f`. For the project owner and developers. **This is an audit. Nothing in it has been implemented.**

How each statement was checked:

- **[run]**: executed today, on temporary storage or read-only
- **[code]**: read in the source today
- **[earlier]**: measured on 28 or 29 December and not repeated today

The milestone numbers follow your new list. They differ from [NEXT_PHASE_PLAN.md](NEXT_PHASE_PLAN.md), which should be treated as background only (see [Numbering](#numbering)).

# 1. Executive summary

- **No milestone from M11 to M20 is complete.** M11 has a finished tool but no human decisions. The others have a base to build on, or nothing.
- **The software is stable. Its conclusions are not proven.** All 131 backend tests, 13 frontend tests and 41 review-page checks pass. No accuracy figure for claims has been checked by a person.
- **The most misleading behaviour today is how conflict is shown.** Five supported claims and one contradicted claim give "The evidence conflicts", support none **[run]**. The investigation page does not show an outcome for each claim, although the data is already stored **[code]**.
- **Four milestones can start without human labels, in part:** M14, M18, M13 and M20.
- **Four must wait for M11 before any scoring or threshold changes:** M12, M16, the follow-up searches in M17, and the claim part of M19. M15 needs its own labelled media instead.
- **Start with M14, step A:** show each claim's outcome and the conflict behind it, using data already saved. It changes no rule, no database table and no model.
- **Two urgent risks are not code:** C: has 2.6 GB free, and all M11 work exists only as uncommitted files on one laptop.

# 2. Verified current status

## Repository

| Item | Finding |
|---|---|
| Branch and commit | `main` at `fd3342f`, identical to `origin/main`. Nothing staged |
| Modified, not committed | `research/HUMAN_REVIEW_GUIDE.md`, `research/README.md`, `research/claim_review.html` |
| Untracked | `research/review/`, `research/experiments/eval_passages.py`, four documents in `docs/` and this report. Also `.claude/`, which should stay out of Git |
| Secrets | `backend/.env` is ignored by Git. Only `.env.example` is tracked |
| Live database | 3 investigations, 3 files, 1 claim run, 3 workflow runs. Integrity check passed |
| Saved evaluation database | 50 claims, 543 sources, 949 passages. Integrity check passed |

## Architecture

| Area | What the code does today |
|---|---|
| Backend | FastAPI, 24 documented paths, about 3,500 lines. Three queues with one worker each: claims, media, workflow |
| Frontend | React, 10 working pages. "Research lab" and "Settings" are placeholders that are not in the menu |
| Database | SQLite, 9 tables, made by `create_all`. No migrations. SQLite foreign keys are not switched on |
| Agents | One master and six specialists on LangGraph. Fixed steps, no language model |
| Claims | spaCy splits and classifies text. Wikipedia, Tavily and Google Fact Check find sources. MiniLM measures relevance and DeBERTa reads stance. `claim-rules-3` decides |
| Media | Community Forensics ViT for images and video frames, SigLIP 2 for image-claim match, wav2vec 2.0 for voice, YuNet for faces |
| Fusion | `cef-baseline/1`: fixed rules, no learned weights, no percentage |
| Lifecycle | Work resumes after a restart. Each agent gets two attempts. Runs end as completed, partial or failed |
| Security | File type from content, size limits, escaped reports, keys kept in headers. No login, roles, host check, origin check or rate limit |

## Status at a glance

| Milestone | State | Safe to start without M11 labels? |
|---|---|---|
| M11 Human evidence review | Tool ready, 0 decisions | This is the label work itself |
| M12 Claim reasoning and relevance | Baseline only | Offline experiments only. No app change |
| M13 Memory | Measured, nothing changed | Yes, if scores stay the same |
| M14 Mixed evidence visibility | Partial | **Yes** |
| M15 Image and voice detection | Image partial, voice not fit for purpose | Data and test design only |
| M16 Cross-modal fusion | Unmeasured baseline | Structure only. No new weights or cut-offs |
| M17 Agent reasoning | Working fixed pipeline | Timeouts and quote checks only |
| M18 Security and hardening | Local basics only | **Yes** |
| M19 Independent benchmark | Development scripts only | Harness only |
| M20 Investigation workspace | History and report only | Mostly |

# 3. Test baseline

Run today. Tests used temporary storage. Both databases and all saved results have the same checksums as before.

| Check | Result |
|---|---|
| Backend, all except the two real-model tests | 129 passed in 27 s |
| Backend, real text models | 1 passed |
| Backend, real image model | 1 passed. See the note below |
| Frontend | 13 passed in 2 files |
| TypeScript | No errors |
| Production build | Built, 1 warning: one 791 kB file, above the 500 kB advice. Written to a temporary folder |
| Review tool, passage scoring and claim scoring self-tests | 3 of 3 passed |
| Replay of saved claim outcomes | 50 of 50 reproduced |
| Review page in Chrome | 41 of 41 passed, no page errors |

**Weak test found.** `test_real_model_runs_end_to_end` was skipped when run by name, although the model is on disk. It looks for the model before the app has set the model folder. It passes when other test files load first, or when `HF_HOME` is set. A skipped test can look like a pass, so automatic tests should fail on unexpected skips.

**Not covered by any automated test:**

- 8 of the 10 working pages, including New investigation, History, Reports and Media
- login, host, origin and rate checks, because they do not exist
- very large video frames, stuck jobs and the statement limit
- real accuracy of any model, on purpose
- anything on GitHub: no test runs there

**Not run:** full investigations with real searches, model evaluations, `npm audit` and a Python package audit.

# 4. Special investigations

## 4.1 Memory

| Question | Answer |
|---|---|
| How much? | About 7 GB reserved with every model loaded **[earlier]** |
| Largest part | SigLIP, about 2.6 GB. Voice about 2.9 GB when loaded alone, 0.6 GB of it shared library. Claim models about 2 to 3 GB **[earlier]** |
| Loaded twice? | **No.** Each model is loaded once and protected by a lock **[code]** |
| Duplicated on the graphics card? | In effect, yes. Moving SigLIP to the card did not reduce memory in use **[earlier]** |
| Released when idle? | **Never [code]** |
| After a graphics card error | That model moves to the processor and stays there until restart. The user is not told **[code]** |
| Today | 2.6 GB RAM free, about 4 GB still reservable, 2.6 GB free on C:. The Android emulator reserves 2.9 GB. **A full investigation could fail in this state [run]** |

## 4.2 Mixed evidence visibility

| Finding | Proof |
|---|---|
| Different claims are pooled. 5 supported and 1 contradicted read as "The evidence conflicts", support none | **[run]** |
| The investigation page lists findings as "Contradicts the claim" **without saying which claim**. It has no outcome per claim. The downloaded report does | **[code]** `RunReport.tsx`, `report.py` |
| Supporting and contradicting passages on that page do not show the source type, so an uncounted source looks equal to an official one | **[code]** |
| A strongly supported claim with an AI image is headlined only as "Media shows signs of being AI-generated" | **[run]** |
| **Text beyond 20 statements is dropped without any message.** 25 sent, 20 kept | **[run]** |
| Only the first 10 checkable claims are researched. The rest appear as "missing or incomplete", with no mention of the limit | **[code]** |

## 4.3 Passage relevance and wrong subject or event

- The only relevance test is a similarity of 0.35, so any passage on the same topic passes **[code]**.
- The stance model must choose between support, neutral and contradiction. It has no answer for "about something else" **[code]**.
- **One wrongly read passage from a strong source is enough to undo a correct result.** Four independent supporting sources, two of them official, plus one news passage read as contradiction, give "mixed". If the opposing passage comes from a reference source, the result stays "supported" **[run]**.
- The other direction is also thin: one official passage alone gives "supported" **[run]**.
- 3 of 7 clear claims came out "mixed" for these reasons **[earlier]**.
- **"Run again" never applies new rules.** Finished research, including its stored outcome, is reused **[code]**. After M12, old cases would silently keep old conclusions.

## 4.4 Media detectors

| Check | Known limits |
|---|---|
| AI image | On Reddit images it misses 34.5% of AI images and wrongly flags 10.9% of real ones. Calibration error is 0.17 there and 0.03 on the benchmark **[earlier]**. Stronger colour made 2 of 6 real photos look AI-made. Pasted AI areas: 0 of 6 found **[earlier]** |
| Voice | **Missed all 40 neural voices** and flagged 12 of 20 older ones. The cut-off was set on the same clips **[earlier]**. Only one neural generator was tried |
| Video | 12 frames scored as stills. No motion, lip sync or face-swap check. A truncated file gives no warning **[earlier]** |
| Forensic hints | Shown to the user but unused in fusion. 12 to 24% of real photos trigger them **[earlier]** |
| Changed models | Saved media results are reused. A new detector would not re-check old files **[code]** |

## 4.5 Cross-modal fusion

- It has never been measured on labelled complete cases.
- Image-claim match accepts nonsense and ignores negation **[earlier]**. Its cut-offs were fitted and checked on photos from the same collection.
- Video and audio content is not compared with the claim. The report says so **[code]**.
- Support for the claim and concern about the file compete for one headline.
- Fusion decides whether a metadata note means "AI-generated" by looking for words such as "generator" in the sentence **[code]**. Rewording a message would change results.

## 4.6 Agents

- **Retries:** two attempts. Refusals, such as a missing key, are not retried. This is tested.
- **Stuck work:** a step stops waiting after 900 seconds, but the job itself keeps running. Because each queue has one worker, a stuck job blocks every later one, and shutdown waits for it too **[code]**.
- **Disagreement:** the agents do not discuss or re-check anything. Conflicts are listed by a few pair rules in fusion.
- **Unsupported conclusions:** agents cannot invent text, and a report fails if a finding cites an address that is not stored **[code]**. The real risk is a wrong stance reading, not invention.
- **Quotes:** the app never opens the cited page to check that a passage is still there.
- **One bad file** can fail the provenance step for all files **[code]**.

## 4.7 Security

| Area | Finding |
|---|---|
| Login and roles | None. Anyone who can reach the API can read and create everything |
| Other websites | A form post with a foreign `Origin` was accepted: 201 **[run]**. JSON sent as plain text was refused: 422 **[run]** |
| Host names | A foreign `Host` header was accepted by the live server: 200 **[run]**. Together with no login, this may let a website read data through DNS rebinding |
| Cost abuse | Starting a run needs no body, so another website that knows an investigation's id could start one. Each researched claim uses 2 Tavily searches **[code]** |
| Rate limits | None. 40 creations in a row were accepted **[run]**. Queues have no limit |
| Uploads | Type, size, damage and image size are checked. **Video resolution and length are not [code]**. Decoders run inside the main process |
| Deletion | Not possible: 405 **[run]** |
| Headers and docs | No protective headers on API answers. `/docs` is open **[run]** |
| Keys | In headers only, never redirected. Tested |

On one computer, with the API on 127.0.0.1, this is a medium risk. **Hosting the app today would be unsafe.**

## 4.8 Benchmarks and leakage

| Leak | Why it matters |
|---|---|
| The 50 claims were used to study errors | They are development data, even after human review |
| **The AI's labels for these claims are public on GitHub** | Reviewers could see them. The open web search could also return the project's own pages |
| The stance model was trained on FEVER, a set of Wikipedia-based facts | Famous facts are its easiest case, so the 50 claims flatter it |
| Core image benchmark | The detector's author trained on related images. The overlap was not checked |
| Voice and image-claim cut-offs | Fitted and checked on the same clips, or on the same photo collection |
| Live search changes daily | The same claim can give another result next week. Only saved passages are repeatable |

The replay script checks the final rules, not the stance model or the search step.

## 4.9 Reports

**Good:** every source is linked, and limits, missing evidence, model versions and file hashes are included. Text is escaped.

**Missing:**

- claim outcomes on the investigation page
- the claim rules version, source-list version and thresholds, which are stored with the claim run but not in the report
- source type beside each quotation
- an executive summary, analyst notes, PDF, and any proof that the file is unchanged

The web page and the downloaded file are two separate layouts, so each change must be made twice.

# 5. Milestones

Difficulty: **S** small, **M** medium, **L** large, **XL** very large or uncertain. Files are named without their full path where that is clear.

## M11: Human evidence review

| | |
|---|---|
| **Exists** | Blind review pages, neutral rules, agreement form, tamper-evident log, exposure flag, disagreement report, release and scoring scripts |
| **Partial** | 50 claims, 389 passages and 20 practice passages are prepared, all pending |
| **Missing** | A named second reviewer, both agreements, every decision, and the released labels |
| **Files** | `research/review/`, `eval_passages.py`, `HUMAN_REVIEW_GUIDE.md` |
| **Tests** | 3 self-tests and 41 browser checks. They prove that the tool works, not that labels are right |
| **Depends on** | People, about 6 to 7 hours each (estimate) |
| **Risk if rushed** | Hurried or AI-assisted labels would make every later figure look better than it is |
| **Remaining** | Agreement, registration, practice, two separate reviews, discussion, release 1.0.0, first human-checked score |

**Accepted when:**

1. Both agreement forms are complete, and exposure is recorded truthfully.
2. Both people have answered all 50 claims and 389 passages.
3. Agreement and kappa are published before discussion. If kappa is below 0.6, the rules are revised and the affected items reviewed again.
4. No item is pending. Every exclusion has a reason.
5. `verify` passes, and the release can be rebuilt with the same checksum.
6. Results are labelled as development data, with Reviewer A shown as not blind.

## M12: Claim reasoning and evidence relevance

| | |
|---|---|
| **Exists** | Search, relevance score, stance model, source types, grouping of copies, fixed outcome rules |
| **Partial** | Quotation filter by word list. Fact-check ratings read in the right direction |
| **Missing** | Heading filter, same-subject and same-event check, sentence-level stance, balanced "mixed" rule, re-assessment of old cases |
| **Files** | `pipeline.py`, `reason.py`, `research.py` (chunks), `nlp.py`, `eval_passages.py` |
| **Tests** | 665 lines in `test_claims.py` cover the rules well, using scripted model answers. None tests relevance on real passages |
| **Depends on** | **M11.** A final accuracy claim also needs M19 |
| **Risk if early** | Rules tuned to four known mistakes, with no way to see what else broke |
| **Remaining** | Offline comparison of each step, chosen method, `claim-rules-4`, re-assess action, visible reasons for rejected passages |

**Accepted when:**

1. Targets are written down after today's method is measured on M11 labels, and before any new method is scored.
2. On M11 passages, fewer unrelated or insufficient passages count as evidence, and the loss of relevant ones is reported with 95% ranges.
3. Fewer clear claims are rated "mixed", with no increase in false claims rated "supported".
4. Rejected passages stay visible with a reason.
5. Old cases keep their stored result and show which rules version made it. Re-assessing is a deliberate action.
6. All existing tests pass, and the ISRO, Mars, PBS and Sydney examples behave correctly. These examples are not a score.

## M13: Memory and resources

| | |
|---|---|
| **Exists** | Single loading, locks, one media worker, processor fallback |
| **Partial** | Memory measured per model. Three savings identified |
| **Missing** | Any change, release of idle models, low-memory warning, memory test |
| **Files** | `nlp.py`, `understanding.py`, `speech.py`, `detector.py`, `analysis.py` |
| **Tests** | Fallback after a graphics card error is tested. Memory is not |
| **Depends on** | Nothing. Share the design with M18, see [section 6](#6-shared-dependencies-and-architecture-problems) |
| **Risk if early** | Low, if scores are compared. Changing number formats could shift results near a cut-off |
| **Remaining** | Smaller stance batch, SigLIP on the processor, then a helper process that closes when idle |

**Accepted when:**

1. Peak reserved memory for one investigation with a claim, an image and a video is at most **4.5 GB** (proposed, about 7 GB today).
2. Every saved passage gives the same reading as before, and scores differ by at most 0.001.
3. Image verdicts and image-claim relations are the same on a fixed set of files.
4. Memory falls after a set idle time, and the next run still works.
5. With too little memory, the user gets a clear message and the server keeps running.
6. The time per investigation is reported before and after.

## M14: Mixed evidence visibility

| | |
|---|---|
| **Exists** | Per-claim report with both sides, strength and groups. Conflict list. Evidence graph |
| **Partial** | The downloaded report lists claim outcomes. The investigation page does not |
| **Missing** | Claim outcomes on the main page, claim names on findings, source types, limit warnings, separate headline for claims and files |
| **Files** | Step A: `RunReport.tsx`, `report.py`, `extract.py`, `pipeline.py`. Step B: `fusion.py` |
| **Tests** | One test covers the investigation report page. Fusion combinations are tested, but not one false claim among several true ones |
| **Depends on** | Nothing |
| **Risk if early** | Step A: low. Step B changes the headline of the assessment, so it needs your explicit approval |
| **Remaining** | **Step A, display only.** Outcome per claim, claim name on every finding, source type on quotations, a message when statements were dropped or not researched. **Step B, fusion.** Results for claims and files shown separately, as `cef-baseline/2` |

**Accepted when, step A:**

1. For 5 supported and 1 contradicted claim, the page shows all six outcomes, and the contradicted one is visible without scrolling or opening anything.
2. Every finding about a claim names that claim.
3. Every quotation shows its source type and whether it can count.
4. Text over a limit gives a message with exact numbers, on the page and in the download.
5. Saved reports from before the change still open.
6. No stored outcome, score or headline changes.

**Accepted when, step B:** one contradicted claim is always named in the headline, a file concern never hides a claim result, and existing single-claim cases without media keep the same assessment.

## M15: Image and voice detection

| | |
|---|---|
| **Exists** | Calibrated image detector with a measured error table. Voice check limited to "flagged" or "inconclusive" |
| **Partial** | Video frames and sound use these checks. Limits are shown |
| **Missing** | Voice model that finds modern voices, tests with edits and phone photos, detection of edited areas, re-analysis after a model change |
| **Files** | `detector.py`, `calibration.json`, `speech.py`, `frames.py`, `score_image_detectors.py` |
| **Tests** | Verdict bands, fallback and formats. No accuracy test, and the voice comparison script was not kept |
| **Depends on** | Labelled media with clear licences, not M11 claim labels. M13 before adding any larger model |
| **Risk if early** | Moving cut-offs on data already used gives false confidence. New models may not fit in 4 GB of graphics memory |
| **Remaining** | Test sets first: several voice generators, edited and phone photos. Then offline comparison, and replacement only if a model passes |

**Accepted when:**

1. Test data covers at least three voice generators and real phone photos, with licences recorded. None of it was used for tuning.
2. Targets are fixed before testing. Proposed: at most 5% of real voices and 5% of real photos flagged.
3. Results are given per generator, compression level and edit type, with 95% ranges.
4. A new model beats the current one on the untouched test, or the current one stays and the failure is published.
5. "Not flagged" is never presented as genuine.
6. Old results show the model version that made them.

## M16: Cross-modal evidence fusion

| | |
|---|---|
| **Exists** | Fixed rules, visible findings, five pair rules, date and GPS checks |
| **Partial** | Image-claim topic match with provisional cut-offs |
| **Missing** | Any measurement, claim comparison for video and audio, protection from nonsense and negated text, structured signals |
| **Files** | `fusion.py`, `understanding.py`, `match_cutoffs.json`, `provenance.py`, `forensics.py` |
| **Tests** | 16 combinations and relation cut-offs. They prove the rules run as written, not that the rules are right |
| **Depends on** | M14 step B, M12, M15, and human-labelled image-claim pairs, which do not exist |
| **Risk if early** | Weights or percentages without labelled cases would be invented confidence |
| **Remaining** | Signal type instead of word search, labelled pairs, about 100 complete cases as a pilot, comparison with simple baselines |

**Accepted when:**

1. Each finding carries a signal type from its source, and rewording a message cannot change a result.
2. Nonsense and negated text is not called "related" on a human-labelled set, at a rate fixed beforehand.
3. "Unrelated" reaches at least 90% precision and 50% recall. This is the project's existing gate.
4. Fusion is compared with claim only, media only and majority choice on the same new cases.
5. No percentage is shown unless calibration is measured on data not used to fit it.

## M17: Multi-agent reasoning

| | |
|---|---|
| **Exists** | Planning by input type, retry, resume, saved steps, citation check |
| **Partial** | A skipped step gives its reason. Conflicts are listed after fusion |
| **Missing** | Real cancellation, follow-up when evidence is thin or conflicts, check of the cited page, reason for each decision |
| **Files** | `workflow.py`, `research.py`, `pipeline.py` |
| **Tests** | 369 lines in `test_workflow.py`, including retry, restart and failure. A stuck job is not tested |
| **Depends on** | M12 and M19 for follow-up searches. M18 before opening web pages |
| **Risk if early** | More searches with a weak stance reader bring more wrong evidence, not better answers. Opening pages adds a new security hole |
| **Remaining** | Recover from stuck jobs, one failed file no longer blocks the others, quote check, limited follow-up search |

**Accepted when:**

1. A stuck job ends within the set time, and the next investigation starts normally.
2. A damaged file affects only its own findings.
3. Follow-up searches stay within a fixed limit and are listed with the reason.
4. On the same claims, more are decided correctly and no more are decided wrongly than without follow-up.
5. A quotation that is no longer on the page is marked, not removed.
6. Private network addresses are refused. Every statement still links to stored evidence.

## M18: Security and hardening

| | |
|---|---|
| **Exists** | Upload checks, request limit, safe file names, escaped reports with a content policy, hidden keys |
| **Partial** | Size limits for files, not for video resolution or length |
| **Missing** | Host and origin checks, login, roles, rate limit, deletion, migrations, backups, automatic tests, audit log, isolated decoding |
| **Files** | `main.py`, `api/*.py`, `uploads.py`, `database/*.py`, new `.github/workflows/` |
| **Tests** | Uploads, escaping, key handling and unknown ids. Nothing on access |
| **Depends on** | Step A: nothing. Step B: your decision to host the app |
| **Risk if early** | Migrations and deletion can lose data, so they need a tested backup first |
| **Remaining** | **Step A, local.** Automatic tests on GitHub, host and origin checks, video limits, queue limit, backup and restore, migrations, deletion. **Step B, hosted.** Accounts, roles, sessions with CSRF protection, rate limits, HTTPS, outside review |

**Accepted when, step A:**

1. Foreign host names and foreign origins are refused on every address that reads or changes data. The local app works as before.
2. A copy of the live database upgrades and rolls back with equal row counts and content.
3. A restored backup opens every case and file.
4. Deleting a case removes its rows and files, asks first, and leaves other cases unchanged.
5. Oversized video and a full queue give clear refusals.
6. GitHub runs all tests on every push, and fails on unexpected skips.

**Accepted when, step B:** a user cannot read, change or guess another user's case on any address, login attempts and costly actions are limited, and an outside review leaves no high-severity finding open.

## M19: Independent benchmark

| | |
|---|---|
| **Exists** | Resumable claim evaluation, passage scoring, replay, saved image scores, model versions |
| **Partial** | Checksums and versions for M11 labels |
| **Missing** | **Any independent test set**, frozen protocol, leakage check, full replay, automatic comparison |
| **Files** | `research/experiments/`, `research/results/` |
| **Tests** | Self-tests of the scripts. Voice and face comparison scripts were not kept, so those figures cannot be repeated |
| **Depends on** | M11 for the review method, M12 for a frozen method. Media tests depend on M15 |
| **Risk if early** | Running the test before the method is frozen uses it up |
| **Remaining** | New claims written by a person, labels by two people, locked protocol, one command, published result |

**Accepted when:**

1. The protocol, targets and method version are locked and dated before the first test run.
2. At least 60 new claims, including 12 truly mixed and some recent or Indian topics. 200 is better.
3. Test claims and labels stay private until after the run. No near-duplicate of a development item.
4. The project's own pages are excluded from search results.
5. Each test use is logged. After any tuning, a new test set is needed.
6. All results are published with 95% ranges, including failures.
7. A repeat from saved evidence gives identical numbers.

## M20: Investigation workspace

| | |
|---|---|
| **Exists** | Dashboard, history, case page, graph, list of reports, HTML download |
| **Partial** | Repeated files are linked between cases. Lists stop at 200 |
| **Missing** | Search, titles, tags, notes, human overrule, timeline, PDF, sharing |
| **Files** | `pages/*.tsx`, `RunReport.tsx`, `report.py`, `models.py` |
| **Tests** | 2 of 10 working pages |
| **Depends on** | M18 step A for the new tables, M14 for the case page. Sharing needs M18 step B |
| **Risk if early** | Easy to overbuild. A polished page can make unproven results look proven |
| **Remaining** | Search and titles, notes, overrule with a reason, report with summary and rule versions, print layout |

**Accepted when:**

1. Someone who did not build the app completes a real case and explains the result correctly, without help.
2. A person can overrule a finding with a reason. Both versions stay visible in the page and the report.
3. Notes and tags survive a restart and appear in the report if chosen.
4. The report names the rules, source list, thresholds and models used.
5. All older cases open unchanged. More than 200 cases can be reached.
6. Main tasks work with the keyboard and on a phone.

# 6. Shared dependencies and architecture problems

| # | Problem | Milestones | Do this once |
|---|---|---|---|
| 1 | Claim conflict is decided in `reason.py`, pooled again in `fusion.py`, and shown in three layouts | M12, M14, M16, M20 | Make the claim outcome the only source. Fusion summarises it and never re-decides |
| 2 | No database migrations | M15, M18, M20 | Add migrations before any new column |
| 3 | Models are never released, **and** untrusted media is decoded in the main process | M13, M18 | One media helper process solves both. Do not build two |
| 4 | Finished claim and media results are always reused | M12, M15 | One re-assess action, with versions shown |
| 5 | Rule versions and thresholds are not in the report | M14, M19, M20 | Add them once, as new fields |
| 6 | Fusion reads meaning from message text | M15, M16 | Pass a signal type with each note |
| 7 | One worker per queue, with no way to cancel | M13, M17, M18 | Design together with number 3 |
| 8 | Saved reports have a fixed structure | M14, M16, M20 | Only add fields. Never rename or remove |

# 7. What can start, and what must wait

**Can start without human labels:**

| Work | Condition |
|---|---|
| M14 step A | Display only |
| M14 step B | Your approval to change the headline |
| M18 step A | Backup tested first |
| M13 | Same scores before and after |
| M17: stuck jobs and failed files | No change to evidence |
| M19: harness and protocol text | No test run |
| M20: search, titles and notes | After migrations |

**Must wait for M11 results:**

- the 0.35 relevance, 0.7 stance and 0.9 duplicate thresholds
- the rules for supported, contradicted and mixed
- any filter that removes passages in the app
- follow-up searches
- calling the 43 of 50 figure anything but provisional

**Must wait for other human-checked data, which M11 does not provide:**

- image-claim cut-offs: labelled image-claim pairs
- image and voice cut-offs: new labelled media
- fusion weights or percentages: labelled complete cases
- any accuracy claim to the public: the M19 test

# 8. Dependency map

```mermaid
flowchart LR
  M14A[M14 A: show outcomes] --> M14B[M14 B: headline]
  M18A[M18 A: local hardening] --> M20[M20 workspace]
  M14A --> M20
  M13[M13 memory] --> M15[M15 detectors]
  M11[M11 human labels] --> M12[M12 claim reasoning]
  M12 --> M19[M19 benchmark]
  M11 --> M19
  M14B --> M16[M16 fusion]
  M12 --> M16
  M15 --> M16
  M12 --> M17[M17 follow-up search]
  M19 --> M17
  M18A --> M17
  M18A --> M18B[M18 B: hosted]
```

# 9. Recommended order

| Step | Work | Size | Why now |
|---|---|---|---|
| 0 | Submit the hackathon entry. Free space on C:. Save the M11 files outside this laptop | S | Protects what exists |
| 1 | **M14 step A** | S | Fixes the most misleading page, with no rule change |
| 2 | M11 reviews, in parallel | People | Everything about accuracy waits for this |
| 3 | M18 step A | M | Automatic tests and migrations protect all later work |
| 4 | M13 | M | Needed before larger models, and for reliable demos |
| 5 | M14 step B, and stuck jobs from M17 | S to M | Independent of labels |
| 6 | M12 | L | Starts when M11 labels are released |
| 7 | M19 for claims | M | Run once, after M12 is frozen |
| 8 | M15, then M16 | L to XL | Need new labelled media |
| 9 | M20, then the rest of M17 | M to L | Build on trusted results |
| Only if hosted | M18 step B | XL | Depends on your decision |

**Smaller option:** steps 0 to 7. That gives an honest, measured claim checker and leaves the detectors labelled as prototypes.

# 10. Risks and safeguards

| Risk | Safeguard |
|---|---|
| **C: fills up and the backend cannot start** | Keep at least 15 GB free, or move the Windows page file to D:. Close the emulator before runs |
| **M11 work is lost** | It is uncommitted and on one laptop. Commit it or copy it elsewhere, after your approval |
| Tuning to known mistakes | Targets first, M11 passages second, new test set last |
| Labels influenced by AI | Exposure recorded, Reviewer B asked directly, both answers kept |
| Old reports break | Add fields only. Open every saved report in a test |
| Data loss from migrations or deletion | Work on a copy, compare counts and content, keep a tested backup |
| Assessment changes by accident | Replay all 50 saved outcomes on every change. Raise the version for any planned change |
| Looks more certain than it is | No percentage without calibration. "Provisional" stays until M19 |
| Licences | Google and Tavily terms, and media licences, must be settled before hosting or publishing data |

# 11. First milestone to implement

**M14 step A: show every claim's outcome and the conflict behind it.**

- **Why this one:** it corrects the most misleading part of the product, needs no labels, and uses data already stored in each report.
- **What it does not touch:** claim rules, fusion rules, thresholds, models, database tables and saved results.
- **Expected files:** `RunReport.tsx`, `api.ts`, `report.py`, a small change to record how many statements were left out, and tests.
- **Done when:** the six criteria under [M14](#m14-mixed-evidence-visibility), step A, are met.
- **Not included:** the headline "The evidence conflicts" stays as it is until you approve step B.

M11 stays the most important milestone, but it now needs people, not code.

# 12. Decisions needed from you

1. Approve M14 step A as the first implementation?
2. Who is Reviewer B?
3. Will the app stay on one computer, or be hosted?
4. May the M11 files be committed, or should they first be copied somewhere else?

# Numbering

Your new list replaces the older one. Parts of the old plan have no clear place in it:

| Older plan | Now |
|---|---|
| M12 image forensics and origin, M14 voice | M15, for detection only |
| M13 video motion, face swaps and lip sync | **Not in the new list** |
| M15 fusion | Split between M12, M14 and M16 |
| M16 links across claims, media, time and place | Partly M16 |
| Content Credentials check and near-copy search | **Not in the new list** |

Decide whether the two missing items are dropped or added later. Until then, the app must keep saying that video is a frame check only.
