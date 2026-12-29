# Milestone 4 readiness: laptop check, dataset, baselines, decisions

Status: DESIGN, 2026-12-28. No images collected, no labels written, no model run for this document.
Details for phases 1 and 2 of the [implementation plan](milestone-4-implementation-plan.md).

## 1. Is the plan realistic on this laptop?

**Yes for the GPU. System memory and drive C: need attention first.**

| Resource | Finding | Verdict |
|---|---|---|
| GPU, RTX 3050 4 GB | Detector, SigLIP 2 and Florence-2 together peaked at 1449 MB (measured 24 December) | Fits, no swapping |
| RAM, 16 GB | 1.5 GB free on 28 December with normal apps open; as low as 0.9 GB during the claim evaluation | **Main limit** |
| Drive C: | 1.5 GB free. The Windows page file there has grown to 21 GB | **Fix first**: if it cannot grow, programs can fail for lack of memory |
| Drive D: | 43 GB free; models and data live here | Fine |
| Model weights | SigLIP 2 (1432 MB) and Florence-2 (442 MB) already on disk at the pinned revisions | No download |
| Backend | One image worker keeps GPU work serial, and `transformers` 5.27.1 is installed | Fits the existing design |
| Existing detector | Separate model, table and result | Unaffected if a failure in the new step is kept separate |

- **Not measured:** system memory while SigLIP 2 loads next to the claim models. Its file is 1.4 GB, so loading could briefly need about that much.
  Load it directly as float16 and measure in phase 2.
- **Run phase 2 with the backend stopped** and heavy apps closed.
- **The gate still stands.** The provisional evaluation does not satisfy it: phase 3 waits for human-approved claim labels.

## 2. Dataset: 120 images, 360 pairs

### The local images are not enough

Wrong-place and wrong-date pairs need photos whose **true** place or date is known. Among the real images in OpenFakeTiny:

| Local source | Real images | Caption naming a place | Caption with a year | EXIF date |
|---|---:|---:|---:|---:|
| LAION | 184 | 23 | 21 | 10 |
| DOCCI | 197 | no captions here | | 0 |
| ImageNet | 444 | no captions here | | 37 |
| Pexels | 117 | no captions here | | 0 |
| Reddit | 230 | no captions here | | 0 |

Place names were counted automatically, and an EXIF date can be an edit date, so usable numbers are lower still. The earlier plan to use local images first
does not work for these pairs.

**Recommended source: Wikimedia Commons**, about 120 photos picked by hand. File pages usually give a date, often a place, and a licence for each photo, and Commons
accepts only licences that allow commercial use. Page details are written by users, so a person must confirm them. Collecting the photos needs your approval.

### Pairs

Every image gets three claims. 60 images have a confirmed place, and 60 have a confirmed date.

| Kind | Pairs | How it is built | Relation | Context |
|---|---:|---|---|---|
| `match` | 120 | Main subject plus the true place or date | `related` | `correct` |
| `wrong_location` | 60 | The same sentence with only the place changed | `related` | `wrong_location` |
| `wrong_date` | 60 | The same sentence with only the date changed | `related` | `wrong_date` |
| `unrelated` | 120 | Another image's `match` claim: 60 from a similar topic, 60 from a different one | `unrelated` | `not_applicable` |

The last two columns are what each pair is **meant** to be. They are not labels. Changing one detail at a time shows exactly what a system can and cannot see.

### Image rules
- Real photos with a clear main subject, at least 224 pixels on the short side, and a recorded source page, author and licence.
- About 20 each of: city, nature, animals, transport, public events, weather or disasters.
- No claim may identify a person from their face. No graphic images, and no photos centred on children.
- Photos of the same event stay in the same split. A borrowed `unrelated` claim comes from the same split.

### Human-review labels

| Question | Allowed answers | Judged from |
|---|---|---|
| **Relation:** is the claim about what this picture shows? Ignore place and date | `related`, `unrelated`, `cannot_tell` | The image and claim only |
| **Context:** are the stated place and date right? | `correct`, `wrong_location`, `wrong_date`, `not_applicable`, `cannot_tell` | The source page, after the relation is answered |

1. Two people label every pair separately. Neither sees the intended kind or the other's answers.
2. Report agreement as a percentage and Cohen's kappa **before** any discussion.
3. They discuss disagreements. The final label is written by a person, and unresolved pairs are replaced, not guessed.
4. A pair whose final label differs from its intended kind is replaced and labelled again.
5. Nothing is scored until every row has both reviewers' answers, a final label and `human_checked = yes`. No script or AI may fill these in.

### Files
- `research/image_claims/images.csv`: `image_id, file_sha256, source_url, author, licence, topic, true_place, true_date, split`
- `research/image_claims/pairs.csv`: `pair_id, image_id, claim, intended_kind, relation_a, context_a, relation_b, context_b, relation_final, context_final, human_checked`
- Images stay out of git, in `research/datasets/`.

**Split by image:** 40 for fitting (20 place, 20 date), 80 for the test (40 and 40). Fix the split before labelling. Use the test part once.

## 3. Baseline experiment

| System | Method | Cut-offs |
|---|---|---|
| Majority class | Always `related`: right for 240 of 360 pairs by design | None |
| Rule-based | `related` if the claim and Florence-2's detected objects, caption or visible text share a noun (base form); otherwise `unrelated` | None |
| Caption-based | MiniLM similarity between the Florence-2 caption and the claim | Two, fitted |
| SigLIP 2 | Similarity between the image and the claim | Two, fitted |

- The rule and caption systems use the same saved Florence-2 output, so they differ only in how they compare text.
- Fit on the 40 fitting images: the highest cut-off where at least 95% of pairs called `unrelated` are, and the lowest where at least 95% called
  `related` are. Between them the answer is `unclear`.
- **Place and date are scored apart.** None of these systems can see them reliably. Report how often `wrong_location` and `wrong_date` pairs are called `related`:
  a high rate is expected and shows that `related` does not mean true. The EXIF date check is reported separately, only where a capture date exists.

### Metrics

| Metric | Definition |
|---|---|
| Precision | Of the pairs given a label, the share that really have it. For `related` and `unrelated` separately |
| Recall | Of the pairs that really have a label, the share given it. `unclear` counts as missed |
| F1 | Harmonic mean of the two |
| Confusion matrix | Rows: the four kinds. Columns: `related`, `unrelated`, `unclear` |
| **False related** | `unrelated` pairs called `related`, shown separately for similar and different topics |
| **False unrelated** | `match`, `wrong_location` or `wrong_date` pairs called `unrelated`. The more harmful error: it casts doubt on a genuine picture |
| Also | Share left `unclear`, ROC AUC for the two scored systems, time per pair, peak GPU and system memory |

Give 95% intervals by resampling images, not pairs, because three pairs share each image.

### Decision rule

**Kept unchanged: precision for `unrelated` of at least 90% on the test images, and SigLIP 2 must beat the caption baseline on AUC.** Nothing in the project's
documents justifies changing the 90% target.

- **Known limit:** if a system calls 80 test pairs `unrelated` and 72 are right, that is 90%, but the interval is about 82% to 95%. Report the interval, and do not claim that 90% is proven.
- **Recall floor, added 28 December before any data was collected:** recall for `unrelated` of at least 50% on the test images. Otherwise a system could pass by flagging only a few obvious pairs.
- Precision depends on one third of pairs being unrelated. With fewer unrelated pairs in real use, it would be lower.
- If the rule or caption system does as well, use it and skip SigLIP 2. If nothing passes, show no relation and publish the null result.

## 4. Decisions

Decided by the project owner on 28 December 2026:

| Question | Decision |
|---|---|
| Q1. Non-commercial datasets | Accepted for evaluation only. This set is built from openly licensed photos |
| Q2. Labelling | The owner and one other person each label all 360 pairs separately. AI must not label or approve. **The second person is not named yet** |
| Q3. Reverse image search | Stays off |
| Recall floor | Recall for `unrelated` must be at least 50% |

The options that were considered are kept below.

### Q1. Are non-commercial research datasets acceptable?

| | Technical effect | Research effect |
|---|---|---|
| **Yes, for evaluation only** | More data to choose from. Files must stay out of git and out of the product | Allows comparison with published work, if each set's terms are confirmed |
| **No** | Commons and DOCCI (CC BY 4.0) only | Fewer published comparisons, but results are simpler to share |

**Recommended:** build this set from openly licensed photos either way, and allow non-commercial sets for later evaluation only. The image detector's cut-offs were fitted on
OpenFakeTiny, whose parent dataset is non-commercial, so check that before any commercial use.

### Q2. Who will label and independently review the 360 pairs?

| | Technical effect | Research effect |
|---|---|---|
| **Two people label all 360** | About 6 hours each at one minute per pair | Strongest: agreement is measured on every pair |
| **One labels all, a second labels 120** | About 6 and 2 hours | Acceptable, but agreement is an estimate |
| **One person only** | About 6 hours | Weak: no sign of how subjective the labels are. State it as a limit |

**Recommended:** the owner and one other person label all 360. AI may draft claims but may not label or approve.

### Q3. Should reverse image search remain disabled?

| | Technical effect | Research effect |
|---|---|---|
| **Keep it off** | No new service, key or cost. Uploads stay on this computer | Cannot find where a picture appeared before, so wrong place or date is found only from metadata or visible text |
| **Turn it on** | Needs a provider, consent screen, failure handling and a retention check | The strongest signal for reused pictures, but results change over time |

**Recommended:** keep it off. An uploaded picture may show private people or places, and cannot be recalled once sent. If it is added later, ask for consent for each image.

## 5. Readiness

| Item | State |
|---|---|
| Hardware and models for phase 2 | Ready once C: has more space |
| Dataset design, label rules, metrics | Ready |
| Baseline design and decision rule | Ready, including the recall floor |
| Images | **Not collected**: needs approval to download about 120 Commons photos |
| Labels | **None**: the second reviewer must be named first |
| SigLIP 2 in the backend (phase 3) | **Blocked** by the claim-label gate and the phase 2 result |

**Order:** free space on C:, name the second reviewer, approve the photo download, collect and check the photos, write the pairs, label them, then run the baselines once.
