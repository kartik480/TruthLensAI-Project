# M11 review report

Date: 30 December 2026.

**Status: not started. No person has registered, agreed to the rules or reviewed anything. M11 is not complete.**

The tool is ready. The review itself needs two people and cannot be done by software. This report has no results, and it
will be completed only from answers that two people give.

## Reviewer participation

| | Reviewer A (`R1`) | Reviewer B (`R2`) |
|---|---|---|
| Person named | No | No |
| Agreement completed | No | No |
| Registered in the tool | No | No |
| Practice finished | 0 of 20 | 0 of 20 |
| Claims reviewed | 0 of 50 | 0 of 50 |
| Passages reviewed | 0 of 389 | 0 of 389 |

## Rules

Version 2, fingerprint `44fc121a7630`. The rules were not changed in this step.

## Exposure status

- **Reviewer A:** nothing recorded yet. The role is planned for a person who has seen the AI's labels, so it will be
  recorded as `yes`, not blind.
- **Reviewer B:** unknown. `no` is accepted only with four "no" answers to the exposure questions.
- The project on GitHub shows the AI's labels, so Reviewer B must not look there.

## Agreement, disagreements and unresolved items

None can be calculated. All 50 claims and 389 passages are pending.

## State of the review tool

| Check | Result |
|---|---|
| Rules fingerprint | `44fc121a7630`; answers made under other rules are refused |
| Exposure | Stored with every answer, so later edits of the register do not hide it |
| "Not verifiable" | Refused without a written explanation |
| Separate answers | Each person has their own pages and files. A page never shows the other person's answers before both have finished |
| Import | Damaged, repeated or changed items are refused, and then nothing from that file is added. Every entry is chained to the one before |
| Disagreements | Different labels, uncertainty, missing evidence and source quality are listed. No answer is chosen automatically. Unsettled items stay pending and block a release |
| Original answers | Kept after discussion. Agreement is calculated only from them |
| Items | 50 claims and 389 passages, the same as before this step |

### Corrected in this step

1. **Practice used real data.** Its 20 passages came from the evaluation database and showed real claims. They are now
   20 invented passages about five invented claims. The tool checks that they repeat no five words in a row from the
   real claims, passages or titles.
2. **The real pages could be made before practice was finished.** The tool now refuses until both people have finished.
3. **Agreement was not recorded.** Registration now needs the fingerprint of the rules that the person confirmed.
4. **"Not blind" depended on one flag.** `no` now needs the four answers.
5. **The claims log could be committed by accident.** Git now ignores it.

## How differences will be settled

1. Both people finish every item alone.
2. The tool lists the items to discuss, without suggesting an answer.
3. Both decide together and write a reason. If they still disagree, a third person decides or the item is left out.
4. Unsettled items stay pending. Consensus answers are stored beside the first answers and never replace them.

## Dataset limitations

- These claims were already used to study the app's errors. Even after the review they are not an independent test.
- 50 claims are few. A result for a single label rests on a handful of claims, so it cannot show small differences.
- Many passages belong to the same claim, so 389 passages are not 389 independent observations. Ranges must be calculated
  per claim.
- 100 of the 389 passages are a random sample of those the app read as neutral, so plain averages over all 389 would mislead.
- If Reviewer A has seen the AI's labels, agreement between that person and the AI is not independent support.
- Practice covers passages only. Searching for sources for a claim is not practised.
- No software can prove that a person, not an AI, chose an answer.

## Recommendations for M12

- Do not start M12 with these labels. There is no human evidence yet that shows what to improve.
- When both reviews are done, look first at the items both people settled alone.
- Keep the 50 claims as a development set, and collect new claims for any test of an improvement.

## What has to happen next

1. Name two people and send each their own part of [REVIEWER_AGREEMENT.md](REVIEWER_AGREEMENT.md), with [RULES.md](RULES.md).
2. When both parts come back, follow Step 2 of [HUMAN_REVIEW_GUIDE.md](../HUMAN_REVIEW_GUIDE.md). The organiser must not
   send that guide to a reviewer, because it shows the AI's labels.
