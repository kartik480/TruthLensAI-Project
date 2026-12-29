# Final completion report

29 December 2026. Changes made on top of commit `8ed846a`.

**The prototype is complete and ready to present on the laptop it was tested on.** All ten milestones work from upload to report. The research is not finished: no person has checked the claim labels or the candidate images, and evidence fusion has no accuracy figure.

## What was fixed today

| Problem | Fix |
|---|---|
| The report did not say when a research service was skipped because its key was missing. It looked as if every source had been searched | "Why this is uncertain" now names each service that was not searched, with the reason. The downloaded report says it too |
| The Claim verification page said "Failed" when one service did not answer, although the other findings were kept | It now says "Partial". Its own text, "Research incomplete", was right and stays |
| A new investigation could be returned as "processing" instead of "pending", depending on timing. A test caught it. It came from the previous status change | The status is read before any work starts |
| "Searched: Fact-check search (not configured)" contradicted itself | It now reads "Research services:" |
| Browser console warning while a step was retried | The two rows now have different keys. No warning appeared in today's retries |

The assessment rules, models, cut-offs and evaluation results are unchanged.

**A missing key does not make a run "Partial".** It is a setup choice, not a failure, so the run can say "Completed" while the report names the gap. After adding a key, start a new investigation, because "Run again" reuses finished research.

## Tests

| Check | Result |
|---|---|
| Backend tests | 131 of 131 passed |
| Frontend tests | 13 of 13 passed |
| Type check and production build | Passed, with the known warning about one 790 KB script file |
| Python imports, installed packages | No errors, no missing packages |
| Addresses used by the frontend | All 19 exist in the backend |

## Checked in the running app

In Chrome, with live sources and a temporary database. Times are from start to finished report, one run each unless stated.

| Case | Result | Time |
|---|---|---|
| `camel.jpg`, two claims | Sources contradict the claim, 24 sources | 44 s |
| `waterfall.webm`, one claim | Not enough evidence to decide, 13 sources | 30 s |
| `speech.wav`, one claim | Sources contradict the claim, 12 sources. Voice inconclusive | 9 s |
| `ai.jpg`, no claim | Inconclusive, 69% | Under 1 s, models already loaded |
| Camel case on the processor only | Same result | 22 s |
| Fact-check key missing | Report names the skipped service | 15 s |
| Every research service blocked | Partial. No invented sources | 25 s |
| Internet back, "Run again" | Partial, Processing, then Completed | 18 s |
| "Retry incomplete research" on the claim page | Partial, then Completed | Not timed |
| Backend stopped in the middle of a run | Clear message, then the page and the run recovered by themselves | 66 s in total |
| Restart | All saved investigations kept | |
| Report download, evidence graph data, history, reports, dashboard | Work, with matching status labels | |
| Pages at desktop and phone width | No page overflowed | |

**Compared with earlier runs:** the four demo files gave the same assessments and the same number of sources. Only the times changed.

The "Failed" label was checked in the browser with a failed run written into the temporary database. A real failure is covered by automated tests.

Backend logs showed no errors, and neither API key appeared in the logs or the downloaded report. The checksums of the real database and the demo files did not change.

## Research and data

| | Status |
|---|---|
| AI-image detector | Measured on 2,500 images |
| Claims | 43 of 50, **provisional** |
| Claim labels | **0 of 50 checked by a person.** 39 have no known concern, 11 are uncertain |
| Candidate images | **0 of 120 approved.** 7 have an unclear licence, 10 an unclear date. None is used in a result |
| Evidence fusion | Works. Accuracy never measured |

Review steps and every uncertain case: [HUMAN_REVIEW_GUIDE.md](../research/HUMAN_REVIEW_GUIDE.md).

## Models

Seven pretrained models, all MIT or Apache-2.0. None was trained in this project. Authors, links and uses: [model credits](../research/MODEL_AND_DEPENDENCY_LICENSE_AUDIT.md#model-credits).

## Remaining limitations

- The voice check missed all 40 modern AI voices tested.
- The video check looks at 12 frames, not motion. Face swaps were not tested.
- Speech is not turned into text, so a claim is not compared with what a recording says.
- The image-claim match compares topics, not places or dates.
- Some true claims end as "Not enough evidence to decide".
- English only, no login, one investigation at a time.
- Setup on a fresh computer was not tested, nor was Wi-Fi switched off for real.
- Reports saved before today do not name skipped services.

No blocking software problem is known.

## Submission checklist

- [x] Tests and build pass
- [x] Four demo cases, outage and recovery checked in the browser
- [x] Presentation guide, backup plan and model credits written
- [x] Changes approved for commit and push
- [ ] Copy the demo files and the research backup to a USB stick or external drive
- [ ] Replace `waterfall.webm` and `ai.jpg` with your own media, and test them
- [ ] Run every example on the presentation laptop and save one report to the USB stick
- [ ] Put the model and media credits in the submission
- [ ] Practise once on the projector
