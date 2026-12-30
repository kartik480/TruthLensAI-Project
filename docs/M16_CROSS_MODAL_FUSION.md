# M16: Cross-modal evidence relations

30 December 2026. For developers and reviewers of TruthLens AI.

**In short:** a report now says how its claims, passages, files and origin data relate, why, and which saved evidence is behind each relation.
It explains the results and does not make them more accurate. The assessment, claim outcomes, models and cut-offs are unchanged, and so is the database layout.

## Architecture

```
six agents  ->  cef/fusion.py (assessment, unchanged)  ->  report
                          |                                  ^
                          +->  cef/cross_modal.py  ----------+
                               records, relations, shared origin
```

The report step calls [cross_modal.py](../backend/app/cef/cross_modal.py) after the assessment is finished. The result is saved in the report as `cross_modal`.
The assessment never reads it. If this layer fails, the report is still made and says that the relations are not saved.

| Found in the audit | Used for |
|---|---|
| `fusion.py`: findings and conflicts, without a way back to the passages or file results | Kept. Its conflicts are now traced to their evidence |
| Picture-claim match, date and place checks, M15 credentials and track timing | Reused as they are |
| Claim research with publisher groups (`independence_group`) | Reused to mark passages that count as one source |
| M20 workspace: overview, graph, sources, files | Extended |
| M15 evaluation framework | Not used. It tests detectors, not relations |
| Speech-to-text, picture descriptions, lip sync | **Do not exist** |

## Evidence representation

One record is one observation.

| Field | Content |
|---|---|
| `id`, `investigation_id`, `claim_id`, `evidence_id`, `source_id` | What it belongs to |
| `modality` | text, image, audio or video |
| `nature` | `quote` (original text), `file_data` (read from the file), `measurement`, or `model` (an AI interpretation) |
| `summary`, `reference` | Excerpt or result, and the database row with the original |
| `time_range` | Seconds in the recording or video, if known |
| `provider`, `version`, `raw_scores` | Search service, detector or check, with its saved scores |
| `classification` | The saved label, unchanged |
| `status` | `ok`, `not_scored`, `failed` or `unavailable` |
| `provenance`, `limitations` | Address, publisher and dates, or file name and SHA-256 |

A field without a saved value is `null` or empty. Nothing is filled in. The quoted text is original, but its label comes from a model or a fact-checker's rating. The record says which.

## Relationship types

| Relation | Based on | Possible results |
|---|---|---|
| Passage and claim | Saved label of the passage | Supporting, contradicting, background, unrelated |
| Source research | Whether research finished and was enough | Uncertain, not available |
| Picture and claim | Similarity of topic | Background, unrelated, uncertain, not available |
| Camera date or GPS and claim | File metadata | Background, disagreement, uncertain |
| Content and claim (sound, video) | Nothing exists | Always "not available" |
| Sound and picture timing | Track lengths (experimental) | Uncertain, nothing to compare, not available |
| Lip sync | Nothing exists | Always "not available" |
| Content Credentials | Signature check | Supporting (file unchanged since signing), disagreement, uncertain, not available |
| Picture and video | The same model scored both | Background, uncertain, not available |
| Two findings | Conflicts and agreements from `fusion.py` | Disagreement, background, uncertain |
| File without a claim, claim without a file | What was uploaded | Nothing to compare, uncertain |

**Not built as asked: "claim supported by an image" and "claim contradicted by an image".** No check in the app can tell. The similarity model only sees whether topics match.
Such labels would invent evidence, so tests make sure that only text passages can contradict a claim.

Each relation has an ID (`R1`), its explanation, the IDs of its records, and what it joins. A relation without records can only say that something is missing or uncertain.

## Fusion logic

- The assessment is still `cef-baseline/1`. No rule, weight or label changed.
- A conflict between two findings leads back to the cited passages and to the file result.
- A picture that does not fit a claim is not called fake, and an AI-generated picture is not used against an event. The page says both.

**An old rule needs a decision.** `fusion.py` lists a conflict when the image check raises an AI concern and the file's metadata names ordinary editing software. That note says nothing about AI.
The rule was left alone, because the baseline should not change without approval. The new layer marks such a case "Uncertain" and explains why. It does not affect the assessment.

## Uncertainty handling

Eight results: supporting, contradicting, background, unrelated, uncertain, disagreement, nothing to compare, not available. Each has its own words.
Stated relations have a solid border, uncertain ones a dashed border, missing and unavailable ones a dotted border.

Shown in: claims on the overview, conflicts, "How the evidence connects", graph details, files, sources, and the downloaded report. Older reports say "Not saved in this report" until the investigation is run again.

## Correlation limitations

Under "Not independent of each other" the report lists:

- passages from the same publisher or repeating the same report,
- results made by the same model, such as a picture and video frames,
- the same file uploaded twice.

Not detected: two publishers that rewrote one press release in different words, different models with the same training data, and near-copies of a picture.

## Test coverage

| Check | Result |
|---|---|
| Backend tests | 309 passed, none skipped (19 new) |
| Frontend tests | 36 passed (5 new) |
| TypeScript check, production build | No errors |
| Three saved investigations, run again on a copy of the database with real models | Same assessment, outcomes and findings |
| Picture, video, recording and claim together in Chrome | Shown correctly on wide and narrow screens, no page errors |

The new backend tests cover text, image, audio and video alone and combined, conflicts, missing parts and source details, failed detectors and comparisons, repeated sources, shared models, partial runs, the graph and the downloaded report.
Every case also checks that all references exist and that nothing is stated without evidence. The detection models are replaced by stand-ins in these tests.

## Known limitations

- Relations are only as good as the results behind them. A misread passage gives a wrong relation.
- Audio and video are never connected with a claim.
- A picture and a video from the same scene are not recognised.
- Reports are larger: the biggest saved one grew from 29 to 78 KB, because the records repeat the excerpts.
- Many claims with many files give long lists.

## Future validation requirements

1. At least 100 investigations with files and claims, collected with known origin and licence.
2. Two people who label each relation independently, without seeing the app's answer, and a third who settles differences. The M11 rules are a model for this, but M11 labels cover passages only.
3. Measure for each relation type how often it is right. Report disagreement between the people too.
4. Test whether investigators decide better with the relations than without them.
5. Before claims are connected with sound: a speech-to-text model tested on several languages and noisy recordings.
