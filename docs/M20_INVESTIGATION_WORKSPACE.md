# M20: Investigation workspace

Date: 30 December 2026. Baseline: commit `a876868`.

This milestone changes how saved results are shown. It does not change models, claim scoring, thresholds, evidence
fusion or agent reasoning. The database layout is unchanged and saved investigations are only read.

## Workspace architecture

An investigation opens in one page with six views. The chosen view and run are part of the address, so a view can be
bookmarked and the browser's back button works.

| View | Shows |
|---|---|
| Overview | Times, counts, unfinished steps, assessment, findings per claim, conflicts, missing evidence |
| Compare evidence | Supporting and contradicting passages side by side, per claim |
| Evidence graph | Sources, passages, claims, media and file origin as selectable boxes |
| Sources | Saved details of every source |
| Files | The uploaded file, its analysis, its origin data and its comparison with claims |
| Timeline | Events with a saved time, and the steps of the run |

## What existed before

Kept: the dashboard, the assessment, findings per claim (M14), run steps, the claim report page, media analysis and the
downloadable report. The old graph joined sources directly to claims and did not show the passages in between. There was
no search, timeline, side-by-side view, source page or player for video and audio.

## Implemented features

1. **Overview and search:** the investigation list shows the result, last activity, counts and unfinished steps. It can
   be searched by claim, file name, result or ID and filtered by status and content.
2. **Evidence graph:** passages are boxes of their own. Lines differ in color and dash pattern. Passages can be filtered
   by relation and claim. A passage whose claim is unknown is not joined to any claim, and the page says so.
3. **Timeline:** only times saved in the database appear as events. An event without a saved time is listed under "No
   time recorded". Steps have a saved order and duration but no time of day, so they are shown apart.
4. **Compare evidence:** the outcome is shown as saved. Claims that were not researched are not described as searched.
5. **Sources:** address, publisher, search service, dates and publisher type. Missing details read "Not available".
   There is no credibility score and no verification badge. Quoted text is marked apart from text written by TruthLens.
6. **Files:** video and audio can be played beside their results. Every detector result says "An indicator, not proof."
   The green shield for "No strong sign of AI generation" was replaced, because it looked like a confirmation.
7. **Runs:** older runs of an investigation can be chosen from a list.

## Data sources

| Shown | Read from |
|---|---|
| Assessment, claims, findings, passages, sources | The saved report of the run |
| Unrelated passages; passage numbers and date types of older reports | The saved claim research of the same run |
| Files and detector results | The saved file analysis |
| Event times | Investigation, file analysis, claim research, sources, run and report |

If claim research was repeated after a report, the page says so and does not mix the newer results into the report.

API changes only add to what was there:

- `GET /api/evidence/{id}/media` returns an uploaded video or recording.
- The run list also returns unfinished steps and the number of claims, passages and sources.
- The claim run list also returns its finishing time.
- New reports also save passage numbers, the search service and the type of date.
- A missing picture file now gives "not found" instead of a server error.

## UI components

| File in `frontend/src` | Purpose |
|---|---|
| `pages/InvestigationDetail.tsx` | Workspace, views, choice of run |
| `pages/History.tsx` | Search and filters |
| `components/EvidenceViews.tsx` | Compare evidence, Sources |
| `components/EvidenceGraph.tsx` | Graph |
| `components/Timeline.tsx` | Timeline |
| `components/FileContext.tsx` | Origin of a file and its comparison with claims |
| `components/evidence.ts` | Passages of a report, grouped by claim |
| `components/ui.tsx` | Shared look of relations, player, investigation list |

No package was added.

## Report improvements

The downloaded report now starts with its status, times and counts. It also has the submitted text, the steps that did
not finish, a claim summary table, passage numbers, fact-checker ratings and a list of source references. Unavailable
details are named. Findings stay under the claim they are saved with, as in M14. Reports saved before M20 can still be
downloaded and are not changed.

## Security

There is still no login: whoever can reach the server can see every investigation. The app is meant for one person on
one computer. The new playback address follows the M18 rules. In Chrome, another website could not load a recording from
it. An address that names a run of another investigation does not show that evidence.

## Test results

| Check | Result |
|---|---|
| Backend tests | 253 passed, 0 skipped (9 new) |
| Frontend tests | 28 passed (12 new) |
| TypeScript check and production build | No errors |
| All pages in Chrome at 1440, 820 and 390 pixels | No sideways scrolling, no page errors |
| Mixed run with video, audio, a picture and three claims | Shown as partial, with the failed step named |
| Playback in Chrome | The video played; the recording loaded with the right length |
| M18 controls in Chrome | Other website could not create or read anything; wrong host names refused; rate limit active |

The Chrome checks used throwaway storage. One used a copy of the saved investigations; the originals were not opened by
the server. New tests are in `backend/tests/test_workspace.py`, `History.test.tsx` and `InvestigationDetail.test.tsx`.

## Remaining limitations

- Lists hold the newest 200 investigations and the newest 200 runs. Search covers only these.
- A graph with many claims is tall and must be scrolled. The claim filter helps.
- Browsers cannot play every format, for example AVI. The page then says so; the analysis stays readable.
- Audible playback of a recording was not confirmed, because the test browser ran without sound.
- When files or claims are processed again, only the newest time is kept.
- Older reports lack passage numbers in the download. The workspace adds them from the saved claim research.
- The report is an HTML file. For a PDF, print it from the browser.
- The views were checked by tests and screenshots, not by investigators using them.
- There is no demo content. Everything shown comes from the database.
