# M11 design: trusted labels for claims and passages

29 December 2026. For the project owner, reviewers and developers. Based on commit `fd3342f`. **Built on 29 December:** the review tool, the rules and the offline scoring script. **Not started:** the review itself. Not built: the comparison of possible fixes, the 60 test claims and the memory changes.

## Summary

- The app's main error happens at **passage level**: a passage is read as evidence when it is not. The 50 claim labels alone cannot show this, so M11 must label passages too.
- **The passages are already saved.** The 28 December evaluation stored 949 passages with their model scores. They can be labelled and scored offline, with no new searches.
- People label first. Then possible fixes are compared offline. The app's rules change only later, with separate approval.
- These 50 claims are a **development set**. Any claim of reliability needs a new test set.
- Memory is a separate, smaller job. The quickest relief is a Windows setting, not code.

The review log, blind page, reviewer IDs, disagreement steps and version rules in [M11_REVIEW_DESIGN.md](M11_REVIEW_DESIGN.md) still apply. This document adds passages, evaluation and memory. **The 120 images move to a later step.**

## 1. What the audit of existing research found

| Finding | Evidence |
|---|---|
| Nothing is reviewed by a person | 0 of 50 claims |
| 86% (43 of 50) is provisional | It uses AI-drafted labels. With only 50 claims, the 95% range is about 74% to 93% |
| "Mixed" has never been tested | No claim has that label, and reviewers cannot choose it. All 3 "mixed" predictions disagree with the drafted label |
| Results can be reproduced offline | Applying the current rules to the saved passages gives the stored outcome for all 42 researched claims |
| Few passages decide the outcomes | Of 949, 506 are marked for or against, and **289 of those come from sources that count** |
| Weak material reaches the rules | Of those 289, 21 look like headings with no real sentence, and 84 are fragments joined with `[...]`. This was a pattern search, not a human judgement |
| A right answer can rest on a wrong reading | "Gagarin was the first human to travel into space" was counted against "Gagarin was the first person on the Moon". The outcome is right, but the passage does not settle the claim |
| **The saved passages have only one copy** | `storage/eval-provisional/truthlens.db` is ignored by Git and is not in the backup folder |

Why wrong readings happen, from the code:

1. The only relevance test is a similarity of 0.35. Any passage on the same topic passes.
2. The stance model must choose between support, neutral and contradiction. It has no answer for "about something else".
3. Headings and joined fragments are scored like full sentences.
4. One strong source on the other side is enough to turn a result into "mixed".

The search step is outside M11: labels cannot show evidence the app never found.

## 2. Reviewing the 50 claims

Two people work separately. The page hides the AI's label and the app's answer. The log records:

| Your field | How it is recorded |
|---|---|
| Original claim | Text and its hash, never edited |
| Correct reference label | `supported`, `contradicted`, `mixed`, `inconclusive`, `not_verifiable` or `cannot_decide` |
| Supporting and contradicting evidence | A list of sources, each marked `for` or `against` |
| Source URL | Required, except for `not_verifiable` |
| Exact quotation | Copied by the reviewer. A `supported` or `contradicted` label needs at least one |
| Publication date | The date, or "none shown". Never guessed |
| Source reliability | The project's existing source types, plus a reason if the reviewer disagrees |
| Decision and notes | Notes required for `mixed`, `cannot_decide` and changed answers |
| Uncertainty | `sure` or `unsure`, with a reason |
| Disagreement | Both first answers are kept, with the final answer, reason and people involved |

- **New rule: `mixed`** means that reliable sources truly disagree about the same claim. It does not mean the reviewer is unsure.
- Reviewers find their own sources and do not use the ones the app found.
- Reviewers use only general rules. The proposed rules for the 11 uncertain claims were dropped, because they gave answers away.
- AI never fills in, suggests or approves a label.

## 3. Checking each passage

### The six labels

| Label | Meaning | Example |
|---|---|---|
| Direct support | The passage itself states the claim | "The tower was completed on 31 March 1889" for "completed in 1889" |
| Direct contradiction | It gives a different value for the same subject and the same fact | The same passage for "completed in 1925" |
| Indirect support | Supports it, but one more step of reasoning is needed | "Unveiled at the 1889 World's Fair" for "completed in 1889" |
| Indirect contradiction | Contradicts it, but one more step is needed | "Canberra is the capital of Australia" for "Sydney is the capital" |
| Unrelated | About another subject or event, even if names, places or topics match | A 2013 Mars mission for a Chandrayaan-3 claim |
| Insufficient | Same subject, but it does not settle the claim | A heading that says only "Chandrayaan-3" |

### Questions for the reviewer, in order

1. Is there a full statement? A heading alone is **insufficient**, unless it states the fact itself.
2. Is it about the **same subject and the same event**? If not, it is **unrelated**. A shared name, place or topic is not enough.
3. Does it speak about the **same fact**, such as the date, place or number? If not, it is **insufficient**.
4. Does it agree or disagree? Is another step of reasoning needed? That gives direct or indirect.

The reviewer also selects the exact words that decided it, and ticks any that apply: heading only, joined fragments, quotes someone else's claim, or needs outside knowledge. If the text is not clear alone, they may open the page and must record that they did.

The page shows the claim, passage, page title and date. **It does not show the app's reading, its scores or the claim's label.**

### Which passages

| Group | Available | To label |
|---|---:|---:|
| Marked for or against, from sources that count | 289 | **All 289** |
| Marked context or unrelated, from sources that count | 329 | **100, chosen at random with a fixed seed** |
| From sources that do not count | 331 | None. They cannot change an outcome |

The 289 show how often the app is wrong when it uses a passage. The 100 show what it misses. **Total: 389 per reviewer**, about 4 to 5 hours at 40 seconds each. This is an estimate, so 20 practice passages come first.

**Smaller option:** both people label 150 passages, chosen at random within each group. It takes under 2 hours, but gives wider error ranges.

The live Chandrayaan-3 run adds 25 passages as separate worked examples, if you agree. They would be read, not changed.

### How the app could check passages later

M11 compares these offline. Nothing is switched on.

```mermaid
flowchart LR
  P[Saved passage] --> A[1. Full sentence?]
  A -- no --> I[Insufficient]
  A -- yes --> B[2. Same subject and event?]
  B -- no --> U[Unrelated]
  B -- yes --> C[3. Stance model, sentence by sentence]
  C --> D[4. Is it only quoting someone?]
  D --> R[Reading and reason]
```

| Step | Method | Would it catch the known errors? |
|---|---|---|
| 1. Full sentence | Remove headings, split at `[...]`, keep the heading only as context | The ISRO heading: yes |
| 2. Same subject and event | Compare names, dates and numbers in the claim with the passage | The Mars passage: yes, because it never mentions Chandrayaan-3 |
| 3. Stance per sentence | The model already in use | Not certain. The PBS "unveiled in 1889" passage may still be misread |
| 4. Quotations | Mark text in someone's own voice | The "Sydney is the capital" quotation: possibly |

- Step 2 can also throw away good passages that say "it" or "the spacecraft". That loss is measured as recall.
- The current model gives three answers, not six. The app may not learn to separate direct from indirect. If so, the report says so.
- No new model is added in M11. A better stance model is considered only if steps 1 to 4 fall short.
- Every rejected passage would stay visible with its reason. None is hidden.

## 4. Evaluation

### Three sets

| Set | Contents | Use |
|---|---|---|
| Development A | About 70% of the 50 claims, with their passages | Building and adjusting |
| Development B | The other 30% | One check before the test. **Not independent**, because all 50 were already used to study errors |
| Test | **60 new claims** and their passages | Run once, after the method is frozen |

- Claims about the same fact, such as Eiffel 1889 and Eiffel 1925, always stay in the same set.
- The new claims are written by a person who has not seen the app's results: 12 of each label, including **12 truly mixed**, with recent news and Indian topics.
- The test costs about 2 web searches for each researched claim, so roughly 100. The passages it returns also need labelling.
- If the method changes after the test, that test set becomes development data and a new one is needed.

### What is measured

| Question | Measure |
|---|---|
| Does it find relevant passages? | Precision and recall. Relevant means any of the four support or contradiction labels |
| Does it read them correctly? | Precision, recall and F1 for support and contradiction, and a full table of errors |
| Does it reject unrelated passages? | Share of unrelated and insufficient passages kept out of the outcome |
| Does it recognise mixed claims? | Precision and recall. **Cannot be measured on the current 50**, unless reviewers label some as mixed |
| Are whole claims right? | Accuracy, F1 per label, error table |
| How does it fail? | False supported, false contradicted and false mixed rates |

Rules for reporting:

- Compare today's method, each step alone, and all steps together, on the same passages.
- Count indirect evidence both ways: as evidence, and as context. Report both.
- Give a 95% range for every figure, calculated over claims, because passages from one claim are not independent.
- Weight the 100 sampled passages to stand for all 329.
- Report agreement between reviewers before discussion, with Cohen's kappa.
- State on each result: development or test, who labelled it, and the versions used.

## 5. Memory

Measured in separate processes on this laptop. "Memory" is what Windows reserves (RAM plus page file). RAM use peaked near 3.4 GB, so the problem is mainly the reserve and the full C: drive.

| Part | Added memory | Notes |
|---|---:|---|
| PyTorch, before any model | about 1.3 GB | Plus 0.2 GB when the graphics card starts |
| Transformers library | about 0.6 GB | Shared by several models |
| **Image-claim model (SigLIP)** | **about 2.6 GB** | **The largest.** Half of its weights are a vocabulary table for many languages |
| Voice model alone | about 2.9 GB | About 0.6 GB of that is the shared library |
| Claim models | about 2 to 3 GB | Includes up to 0.9 GB of working memory for long passages |
| Image detector | about 0.5 GB | |

| Question | Answer |
|---|---|
| Are models loaded more than once? | **No.** Each is loaded once, kept, and protected by a lock |
| Is memory duplicated between processor and graphics card? | **Yes, in effect.** Moving SigLIP's 730 MB to the card added 738 MB, while the RAM in use did not fall. Without the card, the same work peaked about 1 GB lower |
| Can batches be smaller? | Yes. A stance batch of 2 instead of 8 added 0.2 GB instead of 0.4 GB, at the same speed, with identical scores on the 16 longest passages |
| Is cleanup right? | Partly. Models are never released. Releasing SigLIP returned 0.7 GB of the 2.6 GB with the card, but 1.6 GB of 1.8 GB without it |

### Recommended order

| Step | Change | Expected gain | Assessment affected? |
|---|---|---|---|
| 1 | **Move the Windows page file to D:**, which has 35 GB free. You would do this in Windows settings. Close the Android emulator during demos | Stops C: from filling up. The app still needs the same memory | No |
| 2 | Stance batch of 2 | About 0.2 GB, more with short claims and long passages | No difference on 16 passages. Check all 923 |
| 3 | Run SigLIP on the processor | About 1 GB | Scores matched within 0.0001 on 2 claims. Check on more. Slower |
| 4 | Release idle models, or run media models in a helper process that closes when idle | Up to about 4 GB when idle | No, but the next run starts slower. Largest change |

Do step 1 now, and steps 2 and 3 only if they pass the same-score check. Step 4 is needed only if 1 to 3 are not enough. Loading straight onto the graphics card would need another package (`accelerate`), so it is not recommended.

## 6. Files

| New file | Purpose | In Git? |
|---|---|---|
| `research/review/review.py`, `page.html`, `RULES.md` | Page, log, agreement and versions, for claims and passages | Yes |
| `research/review/claims.log.jsonl` | Claim decisions, with reviewer IDs only | Yes, after approval |
| `research/experiments/eval_passages.py` | Offline scoring of saved passages and claims. The comparison of the steps comes later | Yes |
| `research/releases/claims-v1.0.0/`, `passages-v1.0.0/` | Frozen labels. Passages by ID and hash only, with no source text | Yes, after approval |
| `research/datasets/review/` | Passage text, decisive words, passage log, reviewer names | **No**, Git ignores it. New files only |

| Existing file | Change |
|---|---|
| `research/README.md`, `research/HUMAN_REVIEW_GUIDE.md` | New steps |
| `research/claim_review.html` | A line pointing to the new page |

**Later, each with separate approval:** `pipeline.py`, `reason.py` and `fusion.py` for passage checks, "mixed" and per-claim results; `nlp.py` and `understanding.py` for memory.

**Never changed:** the `claim_eval*` label files, existing files in `research/datasets/`, saved results, and both databases. Passage text stays out of the public repository because it belongs to its publishers and the search services' terms may limit sharing.

## 7. M11 is finished when

- The saved passages have a verified second copy.
- All 50 claims are approved or excluded, with every field in section 2.
- All 389 passages are labelled by two people. Agreement before discussion is published. If kappa is below 0.6, the rules are rewritten and those passages reviewed again.
- `eval_passages.py` reproduces the 42 stored outcomes before it tests anything new.
- Today's method and each step are reported on development data, with ranges, beside the provisional 43 of 50.
- The 60 test claims are written and locked. **Running them, and changing the app, belong to the next step.**
- Protected files have the same checksums.

There is no target accuracy yet. Set it after today's method is measured on human labels, and before the test is run.

## 8. Tests

`review.py --self-test` and `eval_passages.py --self-test`, on invented examples:

- Everything listed under Tests in the earlier design.
- All six labels are accepted, and any other is refused.
- The decisive words must appear exactly in the passage.
- The page contains no app reading, score or claim label.
- The same seed always picks the same 100 passages.
- Claims about one fact never fall into two sets.
- Measures match values worked out by hand, including empty groups.
- Replay gives the stored outcome for all 42 claims.
- The databases are opened read-only, and their checksums match before and after.
- Fixed examples: the ISRO heading, the Mars passage, the PBS passage and the Sydney quotation. **They show behaviour. They do not count as a score.**

For any later app change: all 131 backend and 13 frontend tests, unchanged scores for memory work, and one full run of each demo example.

## Risks

| Risk | Response |
|---|---|
| No second reviewer | Release as "checked by one person", never "validated" |
| Fixes fitted to four known errors | Judge on all 389 passages, then on the new test set |
| Reviewers tire | Sessions of 50 passages. Repeat 20 to check consistency |
| Famous, easy facts look too good | The test set has recent and local claims |
| Search results change | Score saved passages. Report live runs separately |

## Order of work

1. Copy the saved evaluation database and check the copy.
2. Agree on the rules and the second reviewer.
3. Build the review tool and offline scoring, with self-tests.
4. Review 20 practice passages, then correct the rules.
5. Review the claims and passages separately, then settle differences.
6. Measure today's method, then compare the steps.
7. Decide, with the results, whether to change the app.
