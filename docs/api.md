# API

Base URL `http://127.0.0.1:8010/api`. Interactive docs with every schema: http://127.0.0.1:8010/docs.
No authentication: keep the server bound to 127.0.0.1. POST bodies need a `Content-Length` header.

## Milestones 1-2

| Method and path | Result |
|---|---|
| `GET /health` | Limits, and `research_providers`: `enabled`, `disabled` or `not_configured` per provider |
| `POST /investigations` | Multipart `claim` and `files`. 201. Images are queued for analysis. Claims are stored, not researched |
| `GET /investigations`, `GET /investigations/{id}` | List (newest 200) and detail with image findings |
| `GET /evidence/{id}/image` | The uploaded image |
| `GET /stats` | Counts by status and media type. `partial` counts investigations whose newest run is partial |
| `GET /models/image`, `GET /models/text` | Model cards |

## Claim Intelligence Engine (milestone 3)

| Method and path | Body | Result |
|---|---|---|
| `POST /claims` | `{"text": "..."}` (JSON only, 1 to 20,000 characters) | 201 `ClaimRun`: new investigation, statements extracted and classified. 422 blank or too long |
| `POST /investigations/{id}/claim-runs` | none | 201 `ClaimRun` for an existing investigation's claim. 404, 409 research running, 422 no claim text |
| `POST /claim-runs/{id}/research` | optional `{"claim_ids": [...]}` | 202, research starts in the background. 409 already running. 422 no verifiable claims, or ids that are not verifiable claims of this run. 503 no provider available (message names the variables to set) |
| `POST /claim-runs/{id}/retry` | none | 202. Researches again only the claims whose research failed or did not finish; complete claims keep their evidence, retried claims have theirs replaced (never duplicated). 409 running, 422 nothing to retry |
| `GET /claim-runs` | `?investigation_id=` optional | History, newest 200: status, counts, outcomes of completed research, number incomplete |
| `GET /claim-runs/{id}` | | `ClaimRun`: status, error, configuration, original text, claims with classification, entities and assessment |
| `GET /claim-runs/{id}/evidence` | | Per claim: `supporting`, `contradicting`, `contextual`, `unrelated` evidence, each with its source |
| `GET /claim-runs/{id}/assessment` | | Per claim `claim-report/1` record (the milestone 4 input), plus `research_complete` for the run |

Poll `GET /claim-runs/{id}` or `/assessment` while `status` is `researching`.

### Values

- `category`: `verifiable`, `opinion`, `prediction`, `unclear`. Only `verifiable` claims are researched.
- `relation`: `supports`, `contradicts`, `context`, `unrelated`.
- `outcome`: `supported`, `contradicted`, `mixed`, `inconclusive`, `not_verifiable`.
- `provider_status`: `ok`, `no_results`, `not_configured`, `disabled`, `timeout`, `error: HTTP 429` and similar.
- `quality.tier`: `official`, `peer_reviewed`, `preprint`, `fact_checker`, `established_news`, `reference`, `user_generated`, `unknown`.
- `confidence` is always `null`: outcomes are not calibrated. `uncertainty` says so in words.
- Three separate measures, none a probability of truth: `scores` on each evidence item (stance model output for that
  passage), `indicators.evidence_strength` (`none`, `weak`, `moderate`, `strong`, `conflicting`: a count of independent
  qualifying sources, with `strength_reason`), and `uncertainty` for the assessment as a whole.
- Each source has `published_at` (as the provider gave it, or `null`), `date_kind` and `retrieved_at` (the latest fetch).

### Example

```powershell
$run = Invoke-RestMethod -Method Post http://127.0.0.1:8010/api/claims -ContentType application/json -Body '{"text":"The Eiffel Tower was completed in 1889."}'
Invoke-RestMethod -Method Post "http://127.0.0.1:8010/api/claim-runs/$($run.id)/research" -ContentType application/json -Body '{}'
Invoke-RestMethod "http://127.0.0.1:8010/api/claim-runs/$($run.id)/assessment"
```

## Investigation runs (milestones 4-10)

| Method and path | Result |
|---|---|
| `POST /investigations/{id}/runs` | 202, starts the agent workflow. Send an empty body with `Content-Length: 0`, otherwise 411 |
| `GET /runs`, `GET /runs/{id}` | List (newest 200, optional `?investigation_id=`), and one run with its steps and report. `inconclusive_reasons` says, by claim id, why a claim is inconclusive; it is worked out from the saved report and not stored |
| `GET /runs/{id}/report.html` | Downloadable report |
| `POST /image-claim` | Compares one image with one claim. Multipart upload |
| `GET /evidence/{id}/frames/{index}` | One sampled video frame |
| `GET /models/image-claim`, `/models/video`, `/models/audio` | Model cards with limits |

A run ends as `completed`, `partial` (one or more agents could not finish) or `failed`.

The `status` of an investigation follows its newest run (`processing` while it runs). Without a run, it is the status of the file or
claim processing.
