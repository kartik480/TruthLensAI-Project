# Final demo polish report

29 December 2026. Changes made on top of commit `1cda993` and committed as `8ed846a`. Later changes: [FINAL_COMPLETION_REPORT.md](FINAL_COMPLETION_REPORT.md).

**The project is ready to present on the laptop it was tested on.** The misleading "Completed" label is fixed, and the setup and demo instructions match what was measured. AI models, fusion rules and evaluation results are unchanged.

## The status fix

**Cause:** the label at the top of an investigation showed whether its *files* were processed. It ignored the run that researches the claim and writes the report, so a run with a failed provider still read "Completed".

**Fix:** the API now takes the status from the newest run.

| Newest run | Shown |
|---|---|
| Every step finished or was not needed | Completed |
| A step could not finish, for example because a provider did not answer | Partial |
| No report could be made | Failed |
| Still running | Processing |
| No run yet | The file or claim processing status, as before |

- The investigation page follows the run on screen, so "Run again" and older reports show the right label.
- The page label, step list, Reports, History and dashboard now use the same words. The dashboard counts partial investigations separately.
- **Saved investigations need no conversion.** The status is worked out when it is read. No table or stored value changes.
- The status rule is in `backend/app/database/models.py` (`overall_status`).

## Tests

| Check | Result |
|---|---|
| Backend tests | 130 of 130 passed (1 new, 4 extended) |
| Frontend tests | 13 of 13 passed (4 new) |
| Type check and production build | Passed. The known warning about one large script file (790 KB) remains |
| Browser, with investigations saved before the fix | Two partial runs now read "Partial" on the page, in Reports and in History; completed ones still read "Completed" |
| Browser, "Run again" on a partial run | Partial, then Processing, then Completed. Its older report still opens as "Partial" |
| Browser console | No errors in these checks |

The browser checks used a temporary database. The checksum of the real one did not change. "Failed" was checked by automated tests, not in the browser.

## Files changed

| Area | Files |
|---|---|
| Backend | `app/database/models.py`, `app/schemas/investigation.py`, `app/api/investigations.py` |
| Frontend | `src/api.ts`, `src/components/ui.tsx`, `src/components/RunReport.tsx`, `src/pages/InvestigationDetail.tsx`, `src/pages/Reports.tsx`, `src/pages/Dashboard.tsx` |
| Tests | `backend/tests/test_workflow.py`, `frontend/src/pages/InvestigationDetail.test.tsx` |
| Setup | `README.md` (Python 3.11, model downloads, `HF_HUB_OFFLINE`, launch commands, troubleshooting), `docs/handoff.md` |
| Demo | `docs/FINAL_DEMO_GUIDE.md` (measured times, address, commands) |
| Reference | `docs/api.md`, `docs/architecture.md` |
| New | This report and `docs/POST_COMMIT_DEMO_VERIFICATION.md`, which describes the state before this fix |

## Remaining limitations

- **Setup on a fresh computer has not been tested.**
- The Claim verification page describes only the claim research. When a provider fails, it says "Failed" and "Research incomplete", not "Partial".
- A provider without a key counts as skipped, not failed. The run can still read "Completed", and the claim report names the skipped provider.
- While a step is retried, the browser console can show one harmless warning.
- Claim accuracy (43 of 50) is provisional: no person has checked the labels.
- The voice check missed all 40 modern AI voices tested, and the video check looks at single frames only.

## Before presenting

1. Review and approve these changes, then commit and push them.
2. Start the app with the commands in the [demo guide](FINAL_DEMO_GUIDE.md) and run each example once.
3. Practise once on the projector.
