# TruthLens AI: audit and roadmap, M11 to M20

29 December 2026, commit `fd3342f`. For the project owner and developers. **This is a proposal. Nothing in it is built.**
M11 has its own document: [M11_REVIEW_DESIGN.md](M11_REVIEW_DESIGN.md).

## Summary

- **The base is sound.** The full path from upload to report works, failures are reported, and results keep their sources. Extend it, do not rebuild it.
- **The main gap is proof, not features.** No claim label has been checked by a person, fusion has never been measured, and video was tried on two test clips and one filmed clip.
- **One fusion rule hides false claims.** See finding 1.
- **Recommended order:** foundations, M11, M19, M15, then M14 and M12, M16, M13, M17. M18 and M20 depend on whether other people will use the app.

# 1. Audit

Checked by reading the backend, the main frontend pages and the research scripts, and by running the tests: 131 backend and 13 frontend tests pass, and so does the self-test of `eval_claims.py`.

**Working** means built and tested. **Partial** means useful but with a known gap. **Unproven** means it runs but nobody has shown that its answers are right.

| Area | State | What the code does | Gap |
|---|---|---|---|
| Backend and API | Working | FastAPI, 24 addresses, file type read from content, size limits | No way to delete an investigation. Lists stop at 200 |
| Database | Partial | SQLite, 9 tables, all runs kept | Tables are only ever created, never altered, so the next column change needs a migration tool. SQLite does not enforce links between tables here |
| Background work | Partial | Three single-worker queues that resume after a restart | Works in one process only. One investigation at a time |
| Frontend | Partial | All pages in the menu work | "Research lab" and "Settings" are placeholders, hidden from the menu. Only 2 test files, covering 2 pages |
| AI-image detector | Partial | Whole-image score, measured on 2,500 images | On Reddit images it missed 34.5% of AI ones and wrongly flagged 10.9% of real ones. Misses local edits |
| Image forensics | Unproven | Noise, compression, block-edge and frequency checks | Shown to the user, but not used in fusion. 12 to 24% of real photos trigger the region checks |
| Provenance | Partial | EXIF, generator names, exact copies, date and GPS checks | Content Credentials are detected but their signature is not verified. No near-copy search |
| Image-claim match | Unproven | SigLIP 2 topic similarity | Added before its own gate was met: that gate needed human-checked data. Labelled provisional in the app |
| Video | Unproven | 12 frames, each scored as a still image | No motion, lip sync, face-swap or claim check |
| Audio | Unreliable | Pretrained voice detector | Missed 40 of 40 modern AI voices. Speech is not turned into text |
| Claim research | Partial | Wikipedia, Tavily, Google Fact Check, fixed rules | 43 of 50, provisional. English only. Publisher list is fixed by hand. Most errors come from the stance model |
| Agents | Working | LangGraph, six agents, retry, resume, no language model | The plan is fixed. Agents do not act on what they find |
| Evidence fusion | Unproven | Fixed rules, every finding listed | Never measured. Finding 1 below |
| Evidence graph | Working | Built from stored results | Shows one run. No timeline and no links between cases |
| Reports | Working | HTML with sources, limits and model versions | No PDF or signature |
| Evaluation | Partial | Resumable, refuses unreviewed labels | Fixed to 50 claims. Nothing runs automatically |
| Security | Partial | Local only, links checked, keys kept out of logs | No login, permissions, audit log or deletion. Media decoders run inside the main process |
| Deployment | Missing | Two manual commands | No container, no automatic tests on GitHub, no fresh-computer test |

## Findings to act on

1. **One false claim among true ones is reported as "The evidence conflicts", with no support level.** Tested with 5 supported claims and 1 contradicted. `assess` in `backend/app/cef/fusion.py` pools all claims before it decides. These are different claims, not conflicting evidence. *Fix in M15.*
2. **A true claim with an AI image is headlined only as a media problem.** The support for the claim is listed but not in the headline. *Fix in M15: separate results for claims and media.*
3. **The label review page shows the proposed label first.** That steers the reviewer. It also records no name, date, notes or second opinion. *Fix in M11.*
4. **The 50 claims have already been used to study errors.** Even with human labels they are a development set, not an independent test. *A new test set is part of M19.*
5. **Google's terms may not allow saved fact-check excerpts.** Settle this before any public release. *M18.*
6. **C: has 4.6 GB free.** Earlier work ran short of memory and disk. Free space there before larger models are tried.

An editor extension created `.github/modernize/`, which includes telemetry scripts. Git ignores it. Remove it if you do not use it.

# 2. Roadmap

Difficulty: **S** small, **M** medium, **L** large, **XL** very large or uncertain. Licences marked "checked" were read on GitHub or Hugging Face on 29 December 2026. That page may not cover every file, so check again before use. No candidate model below has been tested here.

## Rules for every milestone

- Existing API fields, saved investigations and reports keep working. New report fields are added, never renamed.
- A new model starts in the research folder. It enters the app only after it beats the current one on data it was not tuned on.
- Targets are written down **before** the test is run. A failed test is published, not hidden.
- No result is called validated without human-approved labels.
- All existing tests pass.

## M11: Human-reviewed ground truth

| | |
|---|---|
| **Existing** | 50 AI-drafted labels, 120 AI-viewed photos, a review page, guides, an evaluation script that refuses unreviewed labels |
| **Missing** | Any human decision, a second reviewer, blind review, reviewer records, versions, audit trail |
| **Approach** | A local review page and an append-only decision log. [Full design](M11_REVIEW_DESIGN.md) |
| **Data and models** | The existing 50 claims and 120 photos. No model |
| **Depends on** | A named second reviewer, and rules for the 11 uncertain claims |
| **Difficulty** | S to build, M for people |
| **Accepted when** | Every item is approved or excluded with a reason, agreement is reported, and the version can be rebuilt from the log |
| **Tests** | Tampered log, missing evidence, unresolved licence, one reviewer only, changed source file |
| **Research check** | Agreement is measured before any discussion |
| **Risks** | The software cannot prove that a person did the review. 50 famous facts stay an easy set |

## M12: Image forensics and provenance

| | |
|---|---|
| **Existing** | Whole-image detector with measured errors, forensic indicators, EXIF, exact-copy check |
| **Missing** | Finding edited areas, verifying Content Credentials, finding near-copies |
| **Approach** | 1. Verify Content Credentials with `c2pa-python`. 2. Find near-copies in your own cases with perceptual hashes (`imagehash`). 3. Test an edit-finding model offline. Add it only if it passes |
| **Data and models** | `c2pa-python` (Apache-2.0, checked), `imagehash` (BSD-2-Clause, checked). TruFor finds edits but is **limited to nonprofit use** (checked). An edited-image test set still has to be chosen |
| **Depends on** | M11, M19. A database migration for the hashes |
| **Difficulty** | M for steps 1 and 2, L for step 3 |
| **Accepted when** | Valid, invalid and missing credentials are told apart. Resized and recompressed copies are found with a measured false-match rate. The edit finder beats today's noise checks at the same false-alarm rate |
| **Tests** | Signed, altered and unsigned files. Resized, cropped and recompressed copies. Existing scores unchanged |
| **Research check** | Error rates by generator, compression and phone camera, with intervals |
| **Risks** | Credentials are often stripped, so their absence means nothing. New generators age every detector. 4 GB of GPU memory limits model size |

## M13: Video

| | |
|---|---|
| **Existing** | 12 frames scored as stills, face boxes, sound sent to the voice check |
| **Missing** | Motion, face swaps, lip sync, matching the video to the claim |
| **Approach** | 1. Sample by scene and match frames to the claim with the existing SigLIP model. 2. Test a face-swap detector on face crops. 3. Test lip sync. Each step ships alone or not at all |
| **Data and models** | GenD face-swap models (MIT, checked on third-party copies; find the authors' own page first). `syncnet_python` (MIT, checked). Deepfake-Eval-2024 (CC BY-SA 4.0 as listed, access on request). DF40 and FaceForensics++: terms unclear, ask first |
| **Depends on** | M11, M19, M14 for the sound |
| **Difficulty** | S for step 1, XL for the rest |
| **Accepted when** | A target set beforehand is met on real face-swap videos that were not used for tuning, with the false-alarm rate on ordinary phone video reported |
| **Tests** | No face, several faces, no sound, variable frame rate, very short and very long files |
| **Research check** | Whole datasets held out, results by compression level, no person in both tuning and test |
| **Risks** | Detectors often fail on methods they have not seen. Dubbing and poor connections look like bad lip sync. Test data shows real people, so keep it private |

## M14: Voice cloning and audio edits

| | |
|---|---|
| **Existing** | One model that caught 12 of 20 older voices and 0 of 40 modern ones, sound measurements |
| **Missing** | A detector that works on modern voices, detection of cuts, transcripts |
| **Approach** | 1. Build the test first. 2. Compare detectors offline. 3. Replace the current model only if one passes; otherwise keep "inconclusive". 4. Add transcripts with `faster-whisper` so spoken claims can be checked |
| **Data and models** | SSL anti-spoofing and AASIST code (MIT, checked; check the weights separately). `faster-whisper` (MIT, checked). ASVspoof 5 (one copy lists ODC-By; confirm with the organisers). MLAAD (**CC BY-NC 4.0**, evaluation only) |
| **Depends on** | M19. M11 for the review method |
| **Difficulty** | L. Transcripts alone: M |
| **Accepted when** | On generators not used for tuning, it catches at least a share fixed beforehand, with at most 5% of real voices flagged |
| **Tests** | Music, silence, phone quality, noise, several speakers, long files, CPU fallback |
| **Research check** | Results per generator, language and recording quality. Never one average alone |
| **Risks** | This may fail. An honest "inconclusive" is then the right result. Transcripts contain mistakes, so a person must confirm a claim before it is researched |

## M15: Evidence fusion

| | |
|---|---|
| **Existing** | Fixed rules, visible findings, grouping of copied sources |
| **Missing** | Results per claim, any accuracy figure, calibration, better detection of shared origins |
| **Approach** | 1. Decide per claim first, then summarise claims and media separately (findings 1 and 2), as `cef-baseline/2`. 2. Stop a passage about another person, place or event from taking a side. 3. Group sources that cite the same report. 4. Consider calibrated confidence only with enough labelled cases |
| **Data and models** | Labelled complete cases: claim, media and the right assessment. About 100 as a first pilot, reviewed as in M11. AVeriTeC for claims: licence unclear, ask first |
| **Depends on** | Step 1: nothing. Steps 2 to 4: M11 and M19 |
| **Difficulty** | S for step 1, L for the rest |
| **Accepted when** | One false claim is never hidden by true ones. Old reports still open. Any improvement is shown on new cases |
| **Tests** | Mixed claims, copied articles, opposite dates, similar events elsewhere, missing services |
| **Research check** | Compare with simple baselines: claim only, media only, majority. Show what each part adds |
| **Risks** | 100 cases are too few to calibrate a probability. Until then, show no percentage |

## M16: Connecting claims, media, time and place

| | |
|---|---|
| **Existing** | Image topic match, camera date and GPS against the claim, links in the graph |
| **Missing** | Video and speech against the claim, text inside images, one timeline of dates and places |
| **Approach** | 1. Turn dates and places from claims, files and sources into one shared list, each with its origin. 2. Read visible text in images. 3. Compare transcripts and video frames with the claim. 4. Reverse image search only with consent for each image |
| **Data and models** | The planned 120 photos and 360 image-claim pairs. A text-reading model to be chosen; Florence-2 is already on this computer. COSMOS code is MIT (checked); image terms unclear |
| **Depends on** | M11 for the photos, M13 step 1, M14 transcripts, M15 step 1 |
| **Difficulty** | L |
| **Accepted when** | The existing gate is met: at least 90% precision and 50% recall for "unrelated", and better than the caption baseline |
| **Tests** | Time zones, unclear dates, same place name in two countries, edited metadata |
| **Research check** | 360 pairs labelled by two people. Fixed split, test part used once |
| **Risks** | Metadata can be faked. Reverse image search sends private pictures to another company and cannot be undone |

## M17: Investigation agents

| | |
|---|---|
| **Existing** | Six fixed-rule agents, retry, step list, links only to stored sources |
| **Missing** | Follow-up searches, opening the original source, a reason for each step |
| **Approach** | 1. Rule-based follow-up: when evidence is thin, search again with different words, up to a fixed limit. 2. Fetch the cited page and check that the quote is there. 3. Record why each step ran. 4. Test a language model for wording searches only, never for findings |
| **Data and models** | No new model for steps 1 to 3. Step 4: a small local model or a paid service, your decision |
| **Depends on** | M15, M19 |
| **Difficulty** | L |
| **Accepted when** | More claims are decided correctly without more wrong decisions, within a fixed search budget. Every statement still links to stored evidence |
| **Tests** | Page gone, page changed, hostile page text, search limit reached, private network addresses refused |
| **Research check** | The same claims with and without follow-up |
| **Risks** | Fetching pages opens new security holes and may break site terms. More searches cost more. A language model makes results harder to repeat |

## M18: Security and production

| | |
|---|---|
| **Existing** | Local use, size limits, file checks, keys outside Git, work resumes after a restart |
| **Missing** | Login, permissions, audit log, deletion, backups, migrations, automatic tests, separate workers |
| **Approach** | **Foundations, first of all:** automatic tests on GitHub, Alembic migrations, backup and restore, deletion. **Only if other people will use it:** accounts and roles, PostgreSQL, a job queue, isolated media decoding, rate limits, HTTPS |
| **Data and models** | None. Alembic is MIT (checked) |
| **Depends on** | Foundations: nothing. The rest: your decision on local or hosted use |
| **Difficulty** | S to M for foundations, XL for hosted use |
| **Accepted when** | The current database upgrades and rolls back on a copy without loss. A restored backup opens every case. A user cannot open another user's case |
| **Tests** | Upgrade from today's schema, access checks on every address, damaged media, worker crash, restore |
| **Research check** | Not needed. An outside security review before public use |
| **Risks** | The highest chance of losing data. Legal duties for personal data. Google, Tavily and `av` terms must be settled first |

## M19: Benchmarks

| | |
|---|---|
| **Existing** | Image, claim and media scripts, saved results, model versions recorded |
| **Missing** | A new independent test set, one command to run, checks against earlier results, saved evidence for repeat runs |
| **Approach** | 1. A small register: dataset version, code version, model versions, result. 2. Replay claims from saved evidence, so rule changes can be tested without new searches. 3. Run quick checks on GitHub and full tests by hand. 4. About 200 new claims, written after the rules are frozen |
| **Data and models** | M11 versions, new claims, the sets named in M12 to M14 |
| **Depends on** | M11 |
| **Difficulty** | M |
| **Accepted when** | Two replays of the same version give the same numbers, and a drop beyond a set limit fails the check |
| **Tests** | Changed dataset refused, missing evidence refused, a planted drop is caught |
| **Research check** | Test sets are kept apart and each use is logged. Intervals on every figure |
| **Risks** | Saved evidence contains other publishers' text: keep it on this computer. Repeated use wears out a test set |

## M20: Investigation workspace

| | |
|---|---|
| **Existing** | History, case page, graph, HTML report |
| **Missing** | Cases that hold several investigations, notes, tags, search, timeline, sharing |
| **Approach** | 1. Cases, notes, tags and search for one person. 2. Timeline from M16. 3. A person can confirm or overrule a finding, and both stay visible. 4. Sharing and roles, only after M18 accounts |
| **Data and models** | None |
| **Depends on** | M18 foundations. Timeline: M16. Sharing: full M18 |
| **Difficulty** | M for one person, XL for teams |
| **Accepted when** | Someone who did not build it can finish a real case and hand over its report without help |
| **Tests** | Existing investigations appear unchanged, notes survive a restart, an overruled finding shows both versions, keyboard use |
| **Research check** | Watch about 5 people do a real task |
| **Risks** | Easy to overbuild. Ask real users first |

# 3. Dependencies

```mermaid
flowchart LR
  F[M18 foundations] --> M12
  F --> M20a[M20 one person]
  M15a[M15 step 1: per-claim result] --> M16
  M11 --> M19
  M19 --> M15b[M15 steps 2 to 4]
  M19 --> M12
  M19 --> M14
  M19 --> M13
  M11 --> M16
  M13 --> M16
  M14 --> M16
  M15b --> M17
  M16 --> M20b[M20 timeline]
  F --> M18b[M18 hosted use]
  M18b --> M20c[M20 teams]
```

# 4. Recommended order

| Step | Work | Why now |
|---|---|---|
| 0 | M18 foundations and M15 step 1 | Safe database changes, automatic tests, and the one rule that hides false claims |
| 1 | **M11** | Everything measured later needs trusted labels |
| 2 | M19 | Shows whether a change helped |
| 3 | M15 steps 2 to 4 | Addresses most of the known claim errors |
| 4 | M14, then M12 | The weakest check first, then cheap provenance gains |
| 5 | M13 step 1, then M16 | Joins the parts together |
| 6 | M13 steps 2 and 3, M17 | Most uncertain, so last |
| When needed | M18 hosted use, M20 | Only when real users are known |

M11 can start before step 0, because it does not touch the app.

**Smaller option:** steps 0 to 3 only. That gives a tool with fewer features but figures people can trust.

# 5. Decisions needed

1. Who is the second reviewer? M11 cannot finish without one.
2. Will the app stay on one computer, or be hosted for others? This decides most of M18 and M20.
3. Do you accept the rules proposed for the 11 uncertain claims? They are in the [M11 design](M11_REVIEW_DESIGN.md#rules-for-the-11-uncertain-claims).
