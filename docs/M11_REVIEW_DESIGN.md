# M11 design: human review and trusted labels

29 December 2026. For the project owner, reviewers and developers. **The tool for claims and passages was built on 29 December. All 50 claims and 120 images are still pending, and the image form is not built.**

> [M11_EVIDENCE_DESIGN.md](M11_EVIDENCE_DESIGN.md) adds passage review, evaluation and memory. Where the two differ, that document applies.

## Goal

Turn AI-drafted labels into labels that two people have checked, with a record that anyone can follow. The software organises the review. **Only people decide.**

## What exists and why it is not enough

| Existing | Problem |
|---|---|
| `research/claim_review.html` | Shows the AI's label before the reviewer answers. Saves no name, date, notes or second opinion |
| `claim_eval.csv` | One `human_checked` column. The page tells the reviewer to replace this file |
| `image_candidate_review.csv` | Has a decision and a reason, but the reviewer's name and date go in a separate note |
| `eval_claims.py` | Refuses unreviewed labels, which is good, but needs exactly these 50 claims, so an unusable claim cannot be left out |

## How it works

```mermaid
flowchart LR
  S[Source files, never changed] --> P[Blind review page]
  P --> A[Reviewer 1 file]
  P --> B[Reviewer 2 file]
  A --> L[Append-only log]
  B --> L
  L --> C{Same answer?}
  C -- yes --> G[Approved]
  C -- no --> D[Discussion, final decision by a person]
  D --> G
  D --> X[Excluded with a reason]
  G --> R[Frozen version]
  X --> R
  R --> E[Evaluation]
```

One command-line script and one offline page. No server, database change or new package.

**Smaller option:** two copies of the CSV and a script that compares them. It is quicker to build, but it cannot hide the AI's label or keep a change history. I recommend the page and log.

## The nine requirements

### 1. Reviewer decisions

- Each reviewer has a short ID, such as `R1`. Names stay in a local file, because the repository is public.
- The page shows the claim or photo first. **The AI's label and note, and the app's answer, are not in the page at all.** They are shown only in the discussion step.
- Claims: `supported`, `contradicted`, `inconclusive`, `not_verifiable`, or `cannot_decide`.
- Images: `accept`, `reject`, or `cannot_decide`. Separate answers cover the picture, the date, the place, the licence and the privacy of people shown.
- Nothing is selected in advance. The reviewer confirms: "I checked this myself. No AI chose this answer."

### 2. Evidence and sources

Each claim decision holds at least one source, except `not_verifiable`. For `inconclusive`, the reviewer lists where they looked. Each source has an address, publisher, type, the date it was read, and a short note on what it says. The reviewer finds their own source and does not use one the app returned.

### 3. Licence check

The reviewer opens the file page and records the licence shown, creator, address and date. The script compares this with the collected data. **An image is approved only if both agree and the licence is on the allowed list.** For the seven unclear images, a reviewer must also record how the question was settled. Otherwise the image is excluded.

### 4. Notes

Free text on every decision. Required for `cannot_decide`, `reject`, any changed answer and every final decision.

### 5. Disagreements

1. Both people finish alone. The script refuses the discussion step before that.
2. It reports agreement as a percentage and as Cohen's kappa, **before** any discussion.
3. They discuss each difference and record a final answer, the reason and who took part.
4. If they still disagree, a third person decides, or the item is excluded. Nobody guesses.

### 6. Approval

The status is always worked out from the log. Nobody can type it in.

| Status | Meaning |
|---|---|
| `pending` | Nobody has reviewed it |
| `one_review` | One person has reviewed it |
| `disputed` | Answers differ, or someone chose `cannot_decide` |
| `approved` | Two people agreed, or a disagreement was settled by people |
| `excluded` | Removed, with a reason |

If a second person cannot be found, a version may be released as **"checked by one person"**. It must never be called validated.

### 7. Versions

- `claims-v1.0.0` is a frozen folder: labels, exclusions and a manifest. A released folder is never changed.
- **1.0.1** corrects a note. **1.1.0** adds or excludes items or changes a label. **2.0.0** changes the rules.
- A reworded claim gets a new ID. The old one is excluded, not edited.
- The manifest holds the SHA-256 of each source file and of the log, the version of the review rules, counts and agreement.

### 8. Repeatable evaluation

- `eval_claims.py` gets a `--release` option. It checks the manifest and writes the version into the results.
- **First, score the saved answers of 28 December against the new labels.** This needs no searches. It shows what the human labels changed.
- A new live run comes second and is reported apart, because search results change.
- Reports say "human-reviewed labels, development set". These 50 claims were already used to study errors, so they are not an independent test.

### 9. Audit trail

- The log only grows. A correction is a new entry that points to the old one.
- Each entry includes the hash of the entry before it, so a later change or removal breaks the chain.
- **Limits:** someone could rewrite the whole chain. Publishing the last hash in Git makes that visible. No software can prove that a person, not an AI, made a choice.

## One log entry

The values are examples, not a real decision.

```json
{"seq": 12, "dataset": "claims", "item_id": "claim-014", "item_sha256": "9f2c...", "reviewer": "R1",
 "step": "independent", "decision": "supported", "decided_at": "2027-01-04T10:12:00+05:30",
 "sources": [{"url": "https://example.org/page", "publisher": "Example", "type": "reference",
              "read_on": "2027-01-04", "says": "Short note"}],
 "notes": "", "rules_version": "1", "attested": true, "replaces": null,
 "prev_sha256": "41ab...", "sha256": "77de..."}
```

`item_sha256` is the hash of the source row the reviewer saw. If that row changes, the decision no longer counts.

## Rules for the 11 uncertain claims

**Replaced on 29 December.** These claim-by-claim rules gave answers away. The reviewers now use only the general rules in `research/review/RULES.md`. Do not show this section to a reviewer.

Agree on these **before** anyone reviews, so that rules are not made to fit an answer. Proposals only:

| Rows | Question | Proposed rule |
|---|---|---|
| 14 | Everyday wording, true only under normal conditions | Judge it as an ordinary reader would. Write the condition in the notes |
| 37 | An official page differs from the scientific consensus | Follow the weight of current reviews by major scientific bodies. Record every official page read, with dates |
| 38, 40, 41 | Nobody named, or no date | Exclude from v1. Write new, precise claims for M19 |
| 39 | Implausible, but cannot be checked | `inconclusive`. Implausible is not the same as disproved |
| 42, 43 | True if any one case fits | `inconclusive` after a recorded search. One reliable report makes it `supported` |
| 48, 49 | Forecasts and plans | `not_verifiable`, because the outcome lies in the future |
| 51 | A question | `not_verifiable`. Questions are not researched |

Row numbers are lines in `claim_eval.csv`. If both reviewers prefer other rules, change them before starting.

## Where files go

| File | In Git? |
|---|---|
| `research/review/review.py`: build the page, import, status, agreement, settle, release, verify | Yes |
| `research/review/page.html`: page template | Yes |
| `research/review/RULES.md`: label and licence rules | Yes |
| `research/review/claims.log.jsonl`: claim decisions with reviewer IDs only | Yes, after your approval |
| `research/releases/claims-v1.0.0/`: labels, exclusions, manifest | Yes, after your approval |
| `research/datasets/review/`: reviewer names, image log, image versions, built pages | **No.** Git already ignores this folder |

**Existing files that would change**

| File | Change |
|---|---|
| `research/experiments/eval_claims.py` | Add `--release` and scoring of saved answers. Current options stay |
| `research/README.md`, `research/HUMAN_REVIEW_GUIDE.md` | New steps |
| `research/claim_review.html` | One line at the top that points to the new page |

**Never changed:** `claim_eval.csv`, `claim_eval.original.csv`, `claim_eval.ai_checked.csv`, `claim_eval_review.csv`, anything already in `research/datasets/`, the saved results, the app and its database.

## Tests

`review.py --self-test`, the same pattern as `eval_claims.py`, on invented items in a temporary folder:

- Changing, removing or reordering a log entry is detected.
- A changed source row cancels its decisions.
- The built page contains no AI label, AI note or app answer.
- Refused: missing source, missing note, unconfirmed decision, unknown reviewer, the same person twice, discussion before both have finished.
- An unresolved or mismatched licence blocks approval.
- Agreement and kappa match values worked out by hand, including when every answer is the same.
- Pending or disputed items block a release. A one-person release is labelled as such.
- Building the same version twice gives identical files. An existing version is never overwritten.
- Stopping during an import leaves the old log intact.
- `eval_claims.py` refuses a changed release. Its old self-test still passes.
- Checksums of all protected files are the same before and after.
- Git tracks nothing in `research/datasets/` except `.gitkeep`.

Also run the full app tests, and try the page by hand in a browser with keyboard only and at phone width.

## Risks

| Risk | Response |
|---|---|
| No second reviewer | Release only as "checked by one person" |
| A reviewer has already seen the AI labels | Record it. The other reviewer should be someone who has not |
| Browser data is lost | The page saves as you go and offers a file to download after each session |
| Dataset files reach GitHub | They stay in the ignored folder, a test checks it, and files are staged by name |
| Reviewer names become public | Only IDs go into Git |
| The score drops | Publish both figures. That is the purpose of the review |
| The only copy is lost | Make the external backup before the review starts. **It is still not done** |

## Build order

1. Agree on the rules and name the second reviewer.
2. Build the log, import, checks and self-test.
3. Build the claims page. Try it on five invented claims.
4. Two people review the 50 claims separately.
5. Agreement, discussion, `claims-v1.0.0`.
6. Score the saved answers again and report both figures.
7. Add the image form and review the 120 photos.

**People's time:** about two hours each for the claims, two to four for the images, and up to an hour for discussion. This is an estimate based on the existing guides.

## M11 is finished when

- All 50 claims are `approved` or `excluded`, each with a full record. The same holds for all 120 images.
- Agreement before discussion is published.
- `verify` passes, and a second build gives identical files.
- The new score stands beside the provisional 43 of 50, with its limits.
- The protected files have the same checksums as today.
