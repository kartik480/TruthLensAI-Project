# Provisional claim evaluation, 28 December 2026

> **Provisional. Not human-validated.** An AI drafted and checked the 50 expected labels; `human_checked` is `no` on every row.
> Do not report these figures as human-validated accuracy.

Results: [claim_eval_provisional.json](claim_eval_provisional.json). Labels: [claim_eval.ai_checked.csv](../claim_eval.ai_checked.csv).

## Summary

- **43 of 50 correct (86.0%)**; 95% interval 73.8% to 93.0% (Wilson).
- **35 of 42 on the claims that were actually researched (83.3%)**; interval 69.4% to 91.7%. The other 8 are opinions, predictions
  and a question, all correctly left unresearched. This is the fairer figure for the research engine.
- **No false claim was called supported.** One claim was wrongly called contradicted.
- The most common cause of error is the stance model misreading a passage, not a lack of sources.

## Validation

| Check | Result |
|---|---|
| Status | `complete`, not resumed |
| Results | 50, all unique, in dataset order, with labels and sources identical to the AI-checked file |
| Claims with incomplete research | 0 |
| Provider failures | 0 |
| Rows marked human-checked | 0 |

Models, thresholds, labels and rules (`claim-rules-3`) were not changed during the run or afterwards.

## Performance

| Label | Precision | Recall | F1 | Claims |
|---|---:|---:|---:|---:|
| supported | 100% | 83.3% | 90.9% | 18 |
| contradicted | 93.8% | 83.3% | 88.2% | 18 |
| inconclusive | 62.5% | 83.3% | 71.4% | 6 |
| not_verifiable | 100% | 100% | 100% | 8 |

Macro F1 over these four labels: 87.6%. No claim is labelled `mixed`, so every `mixed` answer counts as an error.

**Confusion matrix** (rows: expected, columns: predicted)

| | supported | contradicted | inconclusive | mixed | not_verifiable |
|---|---:|---:|---:|---:|---:|
| **supported** | 15 | 0 | 2 | 1 | 0 |
| **contradicted** | 0 | 15 | 1 | 2 | 0 |
| **inconclusive** | 0 | 1 | 5 | 0 | 0 |
| **not_verifiable** | 0 | 0 | 0 | 0 | 8 |

- **False supported:** none (0 of 32 claims not labelled supported).
- **False contradicted:** 1 of 32 claims not labelled contradicted (3.1%): the Kerala pumpkin claim.

| Category assigned by the engine | Correct |
|---|---:|
| verifiable (researched) | 35 of 42 |
| opinion | 4 of 4 |
| prediction | 3 of 3 |
| unclear (a question) | 1 of 1 |

## Providers

"Qualifying" passages come from recognised sources and take a side, so they can affect the verdict. The last column replays
the decision rules on the stored evidence with that provider's passages removed (43 of 50 with all three).

| Provider | Searches that found something | Failures | Qualifying passages | Correct without it |
|---|---:|---:|---:|---:|
| Web (Tavily) | 42 of 42 | 0 | 203 | 14 of 50 |
| Wikipedia | 41 of 42 | 0 | 86 | 42 of 50 |
| Google Fact Check | 3 of 42 | 0 | 0 | 43 of 50 |

- **The engine depends on web search.** Wikipedia alone never satisfies the rules, because a verdict needs a primary source or a strong one.
- **Fact Check contributed nothing to any verdict here.** Its 7 passages were context only. These are textbook facts that
  fact-checkers rarely review, so this says little about its value on viral claims.

## Processing time and hardware

| | |
|---|---|
| Whole run | 49 minutes |
| Per researched claim | median 68 s, fastest 12 s, slowest 94 s |
| Free memory (one reading a minute) | lowest 0.9 GB, average 1.9 GB |
| GPU | at most 360 MB used, 62 °C |

## Every wrong answer

Passage numbers (E9 and so on) refer to the evidence stored for that claim.

| # | Claim | Expected | Predicted | Main cause |
|---|---|---|---|---|
| 1 | The Eiffel Tower was completed in 1889 in Paris. | supported | mixed | Stance model misread a source |
| 2 | Water boils at 100 degrees Celsius at sea level. | supported | inconclusive | Incomplete evidence, plus misreadings |
| 3 | Ottawa is the capital of Canada. | supported | inconclusive | Source rule and source grouping |
| 4 | Toronto is the capital of Canada. | contradicted | inconclusive | Source rule |
| 5 | Adult humans normally have 48 teeth. | contradicted | mixed | Stance model misread a source |
| 6 | India gained independence from British rule in 1965. | contradicted | mixed | Stance model misread three sources |
| 7 | A farmer in Kerala grew a 40 kilogram pumpkin in 2019. | inconclusive | contradicted | Claim interpretation |

1. **Eiffel Tower, 1889.** BBC (E5) and Wikipedia (E6) support it. PBS (E9) says the tower "was unveiled at the Paris World's Fair in 1889",
   which agrees, but the model scored it 0.74 contradiction, just over the 0.70 threshold.
2. **Boiling water.** All qualifying support is from Britannica (E7 to E10), which counts as one source, so the rule could not be met. Two Wikipedia
   passages were also misread as contradictions: one on the Fahrenheit scale (E12), one on Celsius's original reversed scale (E13).
3. **Ottawa.** Twelve qualifying passages support it and none contradicts it. All are Britannica or Wikipedia, which are "reference" sources, not "strong"
   ones. Near-identical text also merged both, with a third site, into a single source group.
4. **Toronto.** Britannica and Wikipedia contradict it, but again both are only "reference" sources. Wikidata's
   "capital and largest city of the province of Ontario" (E3) was misread as support.
5. **48 teeth.** One BBC passage (E1) lists 8 incisors, 4 canines, 8 premolars and 12 molars, which adds up to 32, and was read as support for 48.
   Another BBC passage (E6) says 32, so the same publisher counted on both sides.
6. **India, 1965.** The Hindu (E2, E3) describes the independence of the **Maldives** in 1965. An ABC page (E1) has "1965" in the title of a
   broadcast. All three were read as support, against several sources giving 1947.
7. **Kerala pumpkin.** Stories about other growers' pumpkins, in Tennessee (E2, E4) and North Carolina (E5), were read as contradictions. Someone else
   growing a different pumpkin does not contradict the claim. This is the most serious error, because it gives a definite wrong answer.

## Recommendations

None of these has been implemented. In order of expected value:

1. **Check that a passage is about the same thing before it can take a side.** Compare the main names, places and years in the claim and passage, and
   treat a mismatch as context. Targets errors 6 and 7. Care is needed: a different year is exactly what refutes a false date.
2. **Do not let a claim that something happened once be contradicted by a similar event elsewhere.** Targets error 7.
3. **Do not let one publisher count on both sides.** Keep its clearest passage or treat it as context. Targets error 5.
4. **Test a stricter threshold for contradictions that oppose agreeing sources.** Targets error 1. The threshold must be tuned on other data, not these 50 claims.
5. **Decide whether two independent reference sources should be enough.** Replayed on the stored evidence, this fixes only Toronto (44 of 50) and breaks
   nothing here. Ottawa and boiling water stay wrong, because each has one independent source group. It also lowers the standard of proof, so test it on harder claims first.
6. **Look again at source grouping** so a third site that copies Wikipedia or Britannica does not merge the two. Together with 5, this targets error 3.

After any change, measure on new claims. Tuning on these 50 and then reporting on them would overstate accuracy.

## Limits

- **Labels are not human-verified.** Mistakes in them would change these scores. The pumpkin label depends on not finding a report, which cannot be proven.
- **The set is small and easy:** mostly famous facts, no `mixed` label and no recent news. Do not expect the same accuracy on real posts.
- **With 18 claims per main label,** one error moves its recall by 5.6 points.
- **Some claims also appear in the backend tests,** so the set is not fully independent.
- **Only wrong answers were traced.** Correct answers may include misread passages too.
- **Search results change,** so a new run may differ.

## Reproduce

With the backend running and all three providers configured (about 84 Tavily searches). The output file must not exist yet:

```powershell
python research/experiments/eval_claims.py --provisional --out research/results/claim_eval_provisional_2.json
```
