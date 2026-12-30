# M12: claim reasoning experiment

30 December 2026. **Offline experiment only. The app's claim checking has not changed.**

> **M11 reviewers: do not read this file, or anything in `research/results/`, until your review is finished.** They describe how the app and an AI read the material you are judging.

## Result in short

- On the 50 saved claims, the experiment agrees with the AI-drafted labels on **36 of 42 researched claims. The app agrees on 35.** Three claims moved towards
  the labels and two moved away. A difference of one claim shows nothing, and nobody has checked those labels.
- On 25 invented passages, the experiment put 23 on the right side or rightly left them out. The app managed 18. I wrote these passages and repaired the
  experiment after seeing its first result on them (20), so 23 is optimistic.
- It explains itself better than the app: it says why each passage was not counted, and why a claim is undecided.
- It adds about 6.5 seconds per claim on the processor and needs no new model.
- **Recommendation: do not switch yet.** Wait for the M11 labels, then decide on each check separately.

## How the app reasons today

| Step | Where | What it does |
|---|---|---|
| Split and classify | `claims/extract.py` | Exact sentences from the text. Rules mark each as verifiable, opinion, prediction or unclear. Only verifiable claims are researched. |
| Search queries | `claims/research.py` | Wikipedia gets names and key words. Web search gets the claim, then the claim with refutation words. Fact-check search gets the claim. |
| Passages | `claims/research.py` | Text is cut into pieces of about three sentences. The first 8 per page by shared words are compared. At most 2 per page are kept. |
| Relevance | `claims/pipeline.py` | Similarity of meaning, at least 0.35. |
| Stance | `claims/pipeline.py` | One model reads the **whole passage** against the claim. A score of 0.7 or more means supports or contradicts. Fact-checks use their published rating. |
| Independence | `claims/pipeline.py` | Same publisher, same news agency, same headline or similarity of 0.9 counts as one source group. |
| Outcome | `claims/reason.py` | Fixed rules. One primary source, or two independent groups with a strong one, decide. A strong opposing source makes it mixed. |
| Agents and fusion | `agents/workflow.py`, `cef/fusion.py` | The agents run the steps in order and add no judgement. Fusion uses only the claim outcome and never reads passages, so a wrong outcome is passed on as it is. |

No step compares the subject, the event, the year or a number in the passage with the claim.

## Problems found

| Problem | What the saved passages show |
|---|---|
| Unrelated passages count | Of 289 passages that could affect an outcome, the experiment calls 13 a different subject and finds the subject only elsewhere on the page for 28. |
| Headings count as evidence | 6 of the 289 were only headings, captions or fragments. In the invented cases, both headings were read as support. |
| Wrong event counts | 17 of the 289 were about the right subject but another event. 2 more were similar events elsewhere, used to refute a one-time event. |
| One weak passage makes a claim mixed | One strong source is enough, however many disagree with it. A regression test records this. |
| "Inconclusive" hides four situations | Nothing found, background only, too little evidence, and little evidence that is also divided. |

These counts are the experiment's own reading, not checked facts. I read 26 of the 76 set-aside passages, and some were set aside wrongly.

One further finding matters for any accuracy figure: **an answer can match its label for the wrong reason.** In one claim, most of the app's "contradicting" passages are
about a different event with a similar name. When they are set aside, the claim becomes inconclusive. That counts as a loss for the experiment.

## What was tried

[claim_reasoning.py](../research/experiments/claim_reasoning.py) replays the saved passages. It opens the database read-only, searches nothing, and is never used by the app (a test checks this).

Every passage gets one of six relations and a reason: direct support, direct contradiction, contextual support, contextual contradiction, unrelated, insufficient.
Only the two direct ones can affect an outcome.

| Check | Topic | Rule |
|---|---|---|
| `sentences` | Sentence quality | Headings, fragments and questions are not evidence. |
| `close_reading` | Direct or contextual | If only one sentence takes a side and the whole passage does not, it is context. |
| `subject_event` | Subject, event, similarity | The sentence must name the claim's subject and share the event's words or be close in meaning. Naming another holder of a sole title also counts. |
| `facts` | Time and numbers | Support must repeat the claim's years and numbers. A different year can refute. |
| `one_time` | Event | A similar event elsewhere does not refute "a person in X did Y". |
| `one_voice` | Independence | A publisher read both ways counts for neither side. |
| `copies` | Duplicates | Groups need copied wording (runs of five words), not only the same meaning. |
| `minority` | Contradiction strength | A weaker opposing side is outvoted only by three times as many groups, never if it is a primary source. It stays in the explanation, and the state says `decided_with_dissent`. |

Undecided claims also get a state: `nothing_found`, `background_only`, `thin`, `thin_and_divided` or `research_incomplete`.

Cut-offs: the app's 0.7 for stance. For the new checks: 0.6 similarity, 0.6 shared wording and 3 times as many groups. I chose these by hand and did not adjust them.

## Comparison with the app

Saved claims: 42 researched claims with 949 passages. **The labels were drafted by an AI, are unchecked, and were known during development.**

| Checks added one after another | Agrees with AI labels | False support | False contradiction | Mixed | Inconclusive |
|---|---:|---:|---:|---:|---:|
| The app | 35 | 0 | 1 | 3 | 8 |
| + `sentences` | 35 | 0 | 1 | 3 | 8 |
| + `close_reading` | 35 | 0 | 1 | 3 | 8 |
| + `subject_event` | 34 | 0 | 1 | 3 | 9 |
| + `facts` | 35 | 0 | 1 | 2 | 9 |
| + `one_time` | 36 | 0 | 0 | 2 | 10 |
| + `one_voice` | 35 | 0 | 0 | 2 | 11 |
| + `copies` | 35 | 0 | 0 | 2 | 11 |
| + `minority` (complete) | **36** | 0 | 0 | 1 | 11 |

Leaving out one check at a time gives 35 to 38. The highest, 38, is without `subject_event`. I did not pick that version, because choosing by this score would only fit these 50 claims.

**Three versions were run, and all are reported:**

| Version | Saved claims | Invented cases | Repaired afterwards |
|---|---:|---:|---|
| 1 | 34 | 20 of 25 | Single sentences were read out of context, facts spread over two sentences were lost, "Bridge" alone passed as the same subject, and some real sentences were taken for headings. |
| 2 | 34 | 23 of 25 | Runs of letters, not words, made separate texts look copied, and "one voice" silenced whole groups. |
| 3 (final) | 36 | 23 of 25 | Nothing. The method was frozen, although faults remain. |

**Invented cases.** Their relation is known because each passage was written to have it.

| | App | Experiment |
|---|---:|---:|
| Right side, or rightly not counted | 18 of 25 | 23 of 25 |
| Counted passages that are evidence (relevance precision) | 10 of 16 | 10 of 11 |
| Evidence that was counted (relevance recall) | 10 of 11 | 10 of 11 |
| Exact relation out of six | not available | 19 of 25 |

**Relevance precision and recall on real passages cannot be measured.** No person has labelled any passage yet.

**Cost**, measured on the processor with 5 claims (108 passages, 380 sentences): the app's stance step takes 3.7 seconds per claim and the experiment adds 6.5.
Research for one claim took a median of 68 seconds in the saved evaluation. Memory was 2.1 GB before and after, because the models are the same.

## Can it explain itself?

| Question | Answer |
|---|---|
| Which passages support or contradict? | Yes, by number for each side. |
| Which are irrelevant, and why? | Yes, with a reason. The reason is sometimes wrong. |
| Is conflicting evidence kept? | Yes. No passage is deleted, and outvoted evidence is still listed. |
| Missing or negative evidence? | Told apart, and the text says that finding nothing does not make a claim false. |
| Unsupported conclusions? | Partly. It withdraws an outcome that rests on headings or another event, but cannot tell whether the source itself is right. |
| Why is it uncertain? | Yes, through the states above. |
| Is one weak passage over-weighted? | Less often. A lone strong source still makes a claim mixed when fewer than three groups oppose it. |

## Regressions and limits

- **It is stricter.** Inconclusive answers rise from 8 to 11.
- **Two claims lost their answer.** In one, a single misread Wikipedia passage silenced the rest of Wikipedia, and other sources used a short form of the name. The other is the different-event claim described above.
- **Short names fail.** "The heart" is not recognised as "the human heart", nor "the Wall" as a named wall.
- **Swapped roles fail.** "A taught B" and "B taught A" look alike. Lists that add up to a number are not added up.
- **The stance model is the same one,** so its misreadings of negation and sarcasm remain.
- **The 50 claims are mostly famous facts,** with no recent news and none labelled mixed.
- **Only stored text was used.** Other searches, live results and other languages were not tested.

## Regression tests

[test_claim_reasoning.py](../backend/tests/test_claim_reasoning.py) has 30 tests with invented passages and given stance scores. Many show today's outcome beside the new one.

| Asked for | Covered by |
|---|---|
| Wrong subject, wrong event, wrong date, headings, weak context, direct contradiction | `test_passage_relation` |
| Several supporting passages | `test_several_supporting_passages` |
| One irrelevant passage among strong evidence | `test_irrelevant_passage_among_strong_evidence` |
| Duplicates | `test_copied_report_counts_once`, `test_same_short_fact_in_other_words_is_not_a_copy` |
| Conflicting independent sources | `test_independent_sources_that_disagree_stay_mixed`, and three tests on dissent |
| Insufficient and missing evidence | `test_insufficient_and_missing_evidence_are_told_apart` |
| Unverifiable claims, partial research | `test_unverifiable_claim`, `test_partial_research_is_said` |

Full run: backend 339 passed, frontend 36 passed, type check and build without errors.

## Proposed changes to the app

None is approved or made. In the order I would consider them:

1. **Show why a claim is inconclusive.** This changes wording only and no outcome, so it carries the least risk.
2. **`one_time` and `sentences`.** These are narrow rules. On the saved claims, `one_time` removed the only false contradiction and `sentences` changed no outcome.
3. **`facts` and `minority`.** Useful here, but `minority` can hide a lone source that is right.
4. **`subject_event`, `one_voice`, `copies` and `close_reading`.** Not ready: they cost correct evidence, or showed no benefit.

Each would need a new rules version, so that saved investigations keep the rules they were made with.

## What is needed from M11 first

- Both reviewers finish the 389 planned passages and settle their differences. The M11 rules set no minimum agreement, so agree on one before looking at the result.
- Passage precision, recall and false-side rates for the app and the experiment on those labels, with ranges by claim.
- **New claims that neither I nor the experiment has seen,** including recent news, truly disputed claims and one-time local events. The 50 claims cannot serve as this test.
- Limits agreed beforehand, for example: no increase in false support or false contradiction, and no more than an agreed number of lost answers.

The M11 labels are close to the six relations here but not the same: M11's *indirect* means one step of reasoning away and may count as evidence, while *contextual* here never counts.
Score both ways, as `eval_passages.py` already does.

## Run it again

```powershell
backend\.venv\Scripts\python research\experiments\claim_reasoning.py --cases
backend\.venv\Scripts\python research\experiments\claim_reasoning.py --cpu-cost
backend\.venv\Scripts\python research\experiments\claim_reasoning.py --saved --out research\results\<new name>.json
```

The first full `--saved` run takes about 5 minutes. It needs the saved evaluation database, which is not in Git, and never overwrites a results file.
[claim_reasoning_m12.json](../research/results/claim_reasoning_m12.json) keeps the app's outcome, the experiment's outcome, the AI label and an empty human label in separate fields.
