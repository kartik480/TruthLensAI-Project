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

## Checklist for each claim

1. Open `claim_review.html` in a browser.
2. Read the claim **before** looking at the label or at what the app answered.
3. Find a reliable source yourself, not one the app returned. Use a primary source if possible.
4. Choose the label: supported, contradicted, inconclusive or not verifiable.
5. Save the source address and the date you read it.
6. Mark the row as checked only if you did steps 2 to 5.
7. Leave it pending if you are unsure, and write down why.

If possible, have a second person check the 11 uncertain rows without seeing the first answer. If any label changes, report the old and new results side by side.

**Time:** plan about two to three minutes a claim, so roughly two hours.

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
