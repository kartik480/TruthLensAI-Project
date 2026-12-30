# M17: Agent reliability and recovery

Date: 30 December 2026. Baseline: commit `04439a9`.

This milestone changes how investigations behave when something fails. It does not change models, claim scoring,
thresholds or evidence fusion, and it does not touch saved investigations. It says nothing about how accurate the
results are.

## Existing architecture

A LangGraph "master" plans the steps once and then chooses the next one. The six agents run one after another:

| Agent | Work | Where the slow part runs |
|---|---|---|
| Claim Verification | Finds checkable statements | In the run itself |
| Image Analysis | Analyses all media, compares images with claims | Media worker (one thread, owns the GPU) |
| Source Research | Asks the research services, compares passages | Claims worker (one thread) |
| Provenance | Reads dates, GPS and content credentials | In the run itself |
| Evidence Reasoning | Combines the findings with fixed rules | In the run itself |
| Report Generation | Builds the report from stored results | In the run itself |

Investigations run one at a time. Each step is written to the database, in the run's `trace`. The table layout is
unchanged; "cancelled" is a new value in an existing status column.

## Reliability problems identified

Found by following the code paths:

1. A second attempt that failed threw away the valid partial result of the first.
2. A research retry deleted the old evidence before asking the services, so an outage during the retry lost it.
3. Research held the database write lock while it waited for the services.
4. If the claims could not be read, the report said "There is no checkable claim to research."
5. Retries followed immediately, with no waiting time.
6. After a restart, claims that were already complete were researched again.
7. A file or step that brought the server down would do so again at every start, without a limit.
8. A second server started by accident carried out the same unfinished jobs again.
9. Two simultaneous requests could start the same work twice.
10. An error outside the expected places left a run "running" or "researching" forever, which also blocked retries.
11. There was no way to cancel, and shutting down waited for all remaining claims.
12. One unreadable file failed the origin check for every file.
13. The report did not say in its uncertainty section which steps were unfinished.
14. Checkable claims left out by the limit per run were not mentioned.
15. A failed place lookup was described as "could not be located precisely enough".

## Implemented changes

| Area | Change |
|---|---|
| `backend/app/agents/workflow.py` | Time limit per attempt, waiting time before a retry, cancelling, restart limit, one job per run, first partial result kept, one file cannot fail the others |
| `backend/app/services/claims/pipeline.py` | Evidence replaced only when the new answers are in, finished claims kept after a restart, cancelling between claims, no endless "researching" |
| `backend/app/services/analysis.py` | Clear message for a missing file, limit for files that crash the server, stops between files |
| `backend/app/services/report.py` | Unfinished steps appear under uncertainty |
| `backend/app/services/provenance.py` | A failed place lookup is named as such; its status is the same as before |
| `backend/app/main.py` | Only one server per storage folder; orderly stop |
| `backend/app/database/session.py` | Waits up to 30 seconds for a busy database |
| `backend/app/api/runs.py` | `POST /api/runs/{id}/cancel` |
| Frontend | Cancel button, "Cancelled" label and count |

## Recovery behaviour

- **Server killed during a run:** the next start continues it. The run plans its steps again, but analysed files and
  completely researched claims are reused. Image-claim comparisons and origin checks are repeated.
- **The same run stops the server repeatedly:** it is restarted at most 2 times and then ends as "failed" with a reason.
- **A file stops the server twice during analysis:** it is left out and named; the other files are analysed.
- **Orderly shutdown:** work stops at the next safe point and does not count as a crash.
- **A run that nothing is working on any more:** choosing "Run again" takes it up again. Every server start does so too.
- **Cancel:** a waiting run ends at once, a running one at the next safe point. Stored results stay, and a new run
  reuses them.
- **Database busy when a run ends:** storing the end is tried 3 times. If that fails too, the run stays "running" and
  is taken up again later.

## Retry policy

| Rule | Value |
|---|---|
| Attempts per step | 2 |
| Wait before a retry | 5 seconds, doubled for every further attempt |
| Waiting time allowed inside one attempt | 15 minutes |
| Restarts of one run after a crash | 2 |
| Tries for a file that crashes the server | 2 |

Refusals that a retry cannot fix, such as "no research service configured", are not retried.

If a service that answered before fails during a retry, the earlier evidence and its assessment stay as they were.

## Failure handling

| Status | Meaning |
|---|---|
| Completed | Every needed step finished |
| Partial | There is a report, but at least one step did not finish; the report names it |
| Failed | No report could be made |
| Cancelled | Someone stopped the run; there is no report |

- A failed step adds no evidence. Nothing is filled in for it.
- Missing evidence stays "missing". It never counts for or against a claim.
- Incomplete research still leads to "insufficient evidence", as before.
- Tavily, Google Fact Check and Wikipedia fail independently. The services that did not answer are named, and the
  sources from the others are kept with their addresses.
- Error details stay in the server log. Users see only the kind of error.

## Test results

| Check | Result |
|---|---|
| Backend tests | 244 passed, 0 skipped (206 existing, 38 new) |
| Frontend tests | 16 passed (1 new) |
| TypeScript check and production build | No errors |
| Real server and models, killed after the first of 5 files | Continued and completed; first result kept, all 5 files analysed |
| Second real server on the same storage | Refused to start |
| Three start requests in a row | One accepted, two refused |
| Real run cancelled | Ended after 0.4 seconds; the next run completed |
| M18 controls in Chrome | Other website could not create or read anything; wrong host names refused; rate limit active |

The new tests are in `backend/tests/test_reliability.py`:

| Required case | Test name contains |
|---|---|
| One agent fails | `one_failed_step` |
| Several agents fail | `several_failed_steps` |
| Research service timeout | `failing_service`, `too_slow` |
| Model timeout | `model_timeout` |
| Damaged or missing file | `missing_or_damaged_file` |
| Restart during processing | `killed_server`, `kills_every_server`, `restart_does_not_search` |
| Duplicate job | `simultaneous`, `second_server` |
| Cancellation | `cancel` |
| Partial recovery | `worse_second_attempt`, `failed_retry_keeps` |
| Retries used up | `retries_wait_longer` |
| Database after a failure | `ending_is_stored`, `crash_of_the_workflow` |

Of 36 new tests run against the old code, 33 failed. This shows they test the new behaviour, but it is not a count of
old faults: some fail only because a function they call did not exist yet.

The tests use stand-ins for the models and research services. The real-server checks had research switched off, so
recovery from a real outage of Tavily or Google Fact Check was not tried.

## Remaining limitations

- A model or decoder that is already working cannot be interrupted. The run moves on, but if the model hangs for good,
  the media worker stays blocked until the backend is restarted. Shutting down also waits for it.
- The 15-minute limit covers waiting for the media and claims workers. Claim reading, reasoning and report building
  have no hard limit. The origin check looks at its limit only between files.
- A damaged file is tried once more on every new run. A file left out for crashing the server stays out until it is
  uploaded again.
- If a retry brings a new answer from one service but loses an earlier answer from another, the old evidence is kept
  and the new answer is not merged in.
- The locks protect one server on one computer. Several servers sharing the work would need a job queue.
- Cancelling keeps stored results but gives no report.
- Reports made before M17 are unchanged, so they do not list unfinished steps under uncertainty.
