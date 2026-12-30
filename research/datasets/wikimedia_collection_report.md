# Wikimedia Commons metadata collection

28 December 2026. Metadata only: no image was downloaded and no label was created.
**Every candidate still needs a human check** (`human_checked` is `no` in all rows).

## Result

| | Count |
|---|---:|
| Categories completed | 117 of 117 planned |
| Metadata records collected | 3,944 |
| Unique files | 3,924 |
| Selected candidates | 120 (20 per topic) |
| Not selected | 3,804 |

Topics: city, nature, animals, transport, events, weather. The 120 candidates come from 78 creators.

The category list had 156 entries. 13 were skipped for holding fewer than 8 files and 26 were left out when the list was planned.
At most 40 files were read from each category, so this is a sample and not the full content.

## Coverage

| | All 3,924 files | 120 candidates |
|---|---:|---:|
| Coordinates | 2,403 (61%) | 113 (94%) |
| Exact capture day | 3,629 (92%) | 120 (100%) |
| Both | 2,309 (59%) | 113 (94%) |
| Place named in the file's own text | not measured | 120 (118 in the description, 2 in the title) |

"All files" counts dates in a plain day format. Dates marked as upload dates, ranges and year-only dates are not counted.

## Licences

| Licence | Candidates |
|---|---:|
| CC BY-SA 4.0 | 73 |
| CC BY-SA 3.0 | 25 |
| CC BY 4.0 | 12 |
| CC0 | 5 |
| CC BY 3.0 | 2 |
| CC BY-SA 2.5, CC BY-SA 2.0, CC BY 2.0 | 1 each |

All 120 have a licence URL. All except CC0 require credit to the creator. In the full collection the most common are CC BY-SA 4.0 (2,179),
CC BY-SA 3.0 (755), CC BY 4.0 (335), public domain (202) and CC0 (110).

## How candidates were chosen

1. Rules removed files without a licence URL, a standard Creative Commons licence, a creator, a usable description, or a day or coordinates, and
   files with an extra restriction such as personality rights.
2. An AI assistant read about 300 of the remaining entries as text and picked 120. It did not look at any image, so whether the subject is clear is unchecked.
3. `location_text` was copied word for word from the file's description or title. Category names were never used as proof of place or date.
4. For the picks, a second request fetched the source statement, upload date and current file fingerprint. All pages existed and no file or date had changed.

## Exclusions

Full list with reasons: `wikimedia_exclusions.csv`.

| Reason | Files |
|---|---:|
| Passed the rules but not chosen | 2,989 |
| Description missing or too short | 240 |
| No licence URL (mostly public domain) | 181 |
| Neither an exact day nor coordinates | 110 |
| Not a standard Creative Commons licence | 96 |
| Personality or trademark restriction | 104 |
| Not a photo file type | 48 |
| No creator, or smaller than 224 pixels | 2 |
| Rejected by hand (doubtful licence or date, charts, satellite images, sensitive content) | 16 |
| Kept in reserve | 18 |

Three first picks were replaced after the second request: a Joplin tornado photo copied from Facebook, a Ginza photo copied from Flickr
(licences could not be confirmed), and a sandstorm photo whose date may be a posting date.

## API use

- Requests were sent one at a time, with a pause between them.
- The category collector logged 10 rate-limit responses (HTTP 429). Each asked for 1 to 9 seconds, was obeyed, and succeeded on retry.
- The three detail requests had none.
- Before the collector was slowed down, earlier attempts the same day used two parallel requests and were also refused. Those refusals were not fully logged.

## What a person must check

- That the picture shows a clear main subject matching its description, and nothing graphic or focused on children.
- That place and date are right. They were typed by Commons users or read from cameras, whose clocks can be wrong. Coordinates may mark the camera, not the subject.
- That the licence is valid. A Commons licence tag is the uploader's statement.
- The 10 rows with a `review_note` first, above all `wm-106` (licence at the original source), `wm-112` (date) and `wm-115` (source).

## Files

| File | Content |
|---|---|
| `wikimedia_candidates.csv` | The 120 candidates |
| `wikimedia_exclusions.csv` | Every other file, with a reason |
| `wikimedia_raw_metadata.json` | Everything the collector saved, unchanged |
| `wikimedia_candidate_details.json` | Second-request details for picks and reserves |

This folder is ignored by git, so these files exist only on this computer.
