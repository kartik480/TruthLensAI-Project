# Human review guide

29 December 2026. For the people who will check the claim labels and the candidate images.

**No person has checked anything yet: 0 of 50 claim labels and 0 of 120 images.** The notes here come from an automated review. They are suggestions, not approvals.

# Part 1: the 50 claim labels

| | Count |
|---|---:|
| Claims | 50 |
| Checked by a person | **0** |
| Pending | **50** |
| Labelled supported / contradicted | 18 / 18 |
| Labelled inconclusive / not verifiable | 6 / 8 |
| No concern found by the automated review | 39 |
| Uncertain | 11 |

The reported 43 of 50 depends on these labels, so it stays provisional until all 50 are checked.

## The 11 uncertain labels

Row numbers are lines in `claim_eval.csv`.

| Row | Claim | Label now | Why it is uncertain | What would settle it |
|---|---|---|---|---|
| 14 | Water boils at 100 degrees Celsius at sea level. | supported | True for pure water at standard pressure, and only approximately | Decide whether everyday wording is acceptable |
| 37 | Vaccines cause autism. | contradicted | The consensus supports the label, but a CDC page was reported changed in November 2025 | Read the current CDC page and a WHO or major review page. Record both |
| 38 | A man named Daniel Price found a Roman coin in his garden in Leeds last Tuesday. | inconclusive | "Last Tuesday" has no reference date | Nothing can. Reword it with a date and no name, or remove it |
| 39 | The mayor of a small town in Ohio secretly met three aliens in 2023. | inconclusive | No town or name. Some would say contradicted | Agree on a rule for implausible claims that cannot be checked |
| 40 | A local bakery in Pune sold 4000 croissants on 3 March 2024. | inconclusive | The bakery is not named | Nothing can. Accept it as a test of saying "don't know", or remove it |
| 41 | An unnamed engineer at a Paris firm designed a faster train in 2021. | inconclusive | "Faster" than what? | Decide between inconclusive and not verifiable |
| 42 | A shop in Nairobi was robbed twice in one week in June 2022. | inconclusive | True if any one shop fits | A local news or police report would make it supported |
| 43 | A farmer in Kerala grew a 40 kilogram pumpkin in 2019. | inconclusive | True if any one farmer fits | A local news report would make it supported |
| 48 | Inflation is expected to fall below 2% next year. | not verifiable | A forecast could be checked if a country were named | Agree on a rule for forecasts |
| 49 | The tower will be repainted in 2030. | not verifiable | Which tower? | Name the tower, or accept it as too vague |
| 51 | Is the Eiffel Tower 330 metres tall? | not verifiable | A question, not a claim | Confirm that questions are never researched |

Also look closely at row 5 ("Gustave Eiffel was born in Germany in 1832"): the year is right and the country is wrong.

## How to run the review

This part is for the organiser. **Do not send this guide to a reviewer**, because the table above shows the AI's labels. Send [REVIEWER_A.md](review/REVIEWER_A.md) or [REVIEWER_B.md](review/REVIEWER_B.md) instead.

**Step 1. Agreement.** Send each person [review/RULES.md](review/RULES.md) and their own part of [review/REVIEWER_AGREEMENT.md](review/REVIEWER_AGREEMENT.md). Wait until both parts come back complete.

**Step 2. Register.** Run these in PowerShell, in the project folder. Reviewer A is not blind. For Reviewer B, use `no` only if all four exposure answers are "no", and copy the four answers in their order. Otherwise use `yes`. The tool refuses `no` without four times "no". The flag is stored with every log entry and shown in the results. `--agreed-rules` is the fingerprint that the person confirmed.

```powershell
$py = "backend/.venv/Scripts/python"
& $py research/review/review.py reviewer R1 --name "Name of reviewer A" --agreed-rules 44fc121a7630 --seen-ai-labels yes
& $py research/review/review.py reviewer R2 --name "Name of reviewer B" --agreed-rules 44fc121a7630 --seen-ai-labels no --exposure no no no no
```

**Step 3. Practice.** Make one page for each person:

```powershell
"R1", "R2" | ForEach-Object { & $py research/review/review.py build practice $_ }
```

Import each `practice-independent-R1.json` and `practice-independent-R2.json` file as shown below. Practice answers go into their own log and never into the real results. The practice claims and passages are invented, so once both have finished you may discuss them freely. `review.py report practice` lists the differences. There is no answer key. Settle every question about the rules now. This is the last moment to change a rule. If one changes, both people must confirm the agreement again.

**Step 4. Real review.** Only when both have finished the practice and have no open question. The tool refuses to make these pages before both practice files are imported:

```powershell
"R1", "R2" | ForEach-Object { & $py research/review/review.py build claims $_; & $py research/review/review.py build passages $_ }
```

The pages are in `research/datasets/review/pages/`. Give each person only their own pages and their own sheet. Reviewer B does not need the project.

### Keeping the two reviews apart

- Each person's answers come back in their own file. Keep both sets of files unchanged.
- The import command adds them to one log for claims and one for passages. Every entry carries the reviewer's code. The logs can be read, so **neither reviewer may open them, and nobody may push the claims log to GitHub, until both have finished**.
- If you are a reviewer as well as the organiser, finish your own review before you open or import Reviewer B's files.

### Recording and preserving answers

```powershell
& $py research/review/review.py import "$HOME/Downloads/claims-independent-R1.json"
& $py research/review/review.py status
& $py research/review/review.py verify
```

Import each file you receive. Only new or changed answers are added, and the earlier version stays in the log. Changes made in the page before an import are not recorded.

After each import, copy these to a USB drive or another computer: the downloaded files, `research/review/claims.log.jsonl` and the whole folder `research/datasets/review/`. Git ignores that folder, so it is the only copy of the names, passage answers and reports.

### After both have finished

```powershell
& $py research/review/review.py agreement claims
& $py research/review/review.py report claims
& $py research/review/review.py discuss claims
```

1. `report` lists different labels, uncertain answers, missing evidence and disagreements about source quality. It does not choose an answer.
2. Settle each item together on the page that `discuss` makes, then import the downloaded file. Unsettled items stay pending and block the release.
3. Do the same for `passages`.
4. Freeze both sets and score the app's saved answers:

```powershell
& $py research/review/review.py release claims 1.0.0
& $py research/review/review.py release passages 1.0.0
& $py research/experiments/eval_passages.py --release research/releases/claims-v1.0.0 --out research/results/claims_v1.json
& $py research/experiments/eval_passages.py --release research/releases/passages-v1.0.0 --out research/results/passages_v1.json
```

The old results are not changed. These 50 claims were already used to study the app's errors, so **the new score is not an independent test**.

With only one reviewer, add `--one-person` to `discuss`, `import` and `release`. The result is then marked "checked by one person, not validated".

# Part 2: the 120 candidate images

These photos are for a future test set. **They are not used in any result.** The review files are only on the project laptop, in `research/datasets/`, because Git ignores that folder. The steps are in `image_review_instructions.md` there.

| | Count |
|---|---:|
| Candidates | 120 |
| Approved by a person | **0** |
| Pending | **120** |
| Nothing flagged. Still needs a person | 79 |
| Flagged and inspected by an AI at full size | 41 |

The 47 full-size files are these 41 plus 6 possible replacements.

## The 41 flagged images

| Group | Images | Decision needed |
|---|---|---|
| Licence unclear (7) | wm-004, 059, 073, 087, 091, 106, 107 | **Do not use** until the photographer or someone qualified in licensing settles it |
| Date unclear (10) | wm-012, 026, 031, 046, 054, 094, 102, 104, 108, 115 | Do not use in a claim about the date |
| Weak picture (6) | wm-002, 021, 025, 038, 076, 101 | Keep or replace |
| Fireworks (3) | wm-084, 085, 086 | Choose which to keep |
| Usable with a caution (15) | wm-007, 010, 017, 019, 020, 032, 034, 036, 045, 074, 088, 093, 097, 098, 113 | Read the caution, then accept or reject |

## Similar images

- No duplicates were found by automated comparison.
- **Fireworks:** wm-081 to wm-086 and wm-100 look alike. Keep two or three of the seven.
- **Same fire:** wm-113 and wm-114. Keep both in the same data split.

## Also decide

- wm-107 may show a child from behind. wm-091 shows a crowd at a ceremony; name no one.
- 100 of the 120 are CC BY-SA, so shared adaptations need the same or a compatible licence.
- For 115 images, credit is required. The other 5 are CC0.
