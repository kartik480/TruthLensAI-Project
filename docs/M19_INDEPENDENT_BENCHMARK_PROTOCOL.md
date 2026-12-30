# M19: Independent benchmark protocol

30 December 2026. For the project team and for whoever collects data, labels it or runs the test.

**Status: preparation and tools only.** The evaluation tool exists and was tested on invented records ([section 9](#9-the-evaluation-tool)). No independent test data exists, no benchmark was run, and this document contains no accuracy result for one.
Every existing figure of this project comes from development data.

## 1. What exists today

| Part | Script | What it reports | What it cannot do yet |
|---|---|---|---|
| Images, voice, video | [media_eval.py](../research/experiments/media_eval.py) | Confusion matrix, precision, recall, F1, ROC AUC, false-positive and false-negative rates, 95% intervals for rates, calibration error for images, subgroups. Refuses incomplete labels and copies across splits | On its own: compare with data used earlier, or give intervals for groups, precision, F1 and AUC. `evaluate.py` adds this |
| Image detector choice | `score_image_detectors.py`, `summarize_image_scores.py` | Scores and calibration on OpenFakeTiny | Development only. The second overwrites its result file |
| Voice and video prototypes | `eval_media_prototypes.py` | Counts on 100 clips and two slideshows | Development only |
| Picture-claim match | `fit_match_cutoffs.py` | Cut-offs on 183 photos | Development only. Overwrites its result file |
| Claims | [eval_claims.py](../research/experiments/eval_claims.py) | Accuracy, F1 per label, false support, false contradiction, confusion matrix | **Accepts only the 50 known claims**, does not allow the label "mixed", gives no intervals |
| Passages | [eval_passages.py](../research/experiments/eval_passages.py) | Relevance and side precision and recall, intervals that resample whole claims | Accepts only M11 releases for the saved evaluation |
| Claim reasoning | `claim_reasoning.py` | Comparison of rules (M12) | Development only |
| New claims, passages, fusion cases and media | [evaluate.py](../research/benchmark/evaluate.py) | See section 9. Works on saved answers | Collect the answers from the app. **There is no labelled data for it yet** |

The self-tests of `media_eval.py`, `eval_claims.py` and `eval_passages.py` pass, and all 50 saved claim outcomes can be reproduced.

## 2. Data that is already used

**None of this may be used as independent test data, even with new human labels.** Fingerprints are the first 16 characters of SHA-256.

| Data | Fingerprint | Used for |
|---|---|---|
| OpenFakeTiny core validation, 625 images | `75ea05056a77957f` | Calibrating the image score |
| OpenFakeTiny core test, 1,250 images | `af4d6078f37bc8a2` | Choosing the detector and the 80/20 cut-offs, picture-claim cut-offs (its photos), video slideshows |
| OpenFakeTiny Reddit test, 1,250 images | `96f64b123675533b` | Choosing the detector and the cut-offs, error study in M15 |
| 100 voice clips (40 LibriSpeech, 40 MMS, 20 Windows) | `media_prototype_check.json` holds one per group | Setting the 0.85 cut-off, error study in M15 |
| 50 claims | `f7599d3c6983fbad` | Provisional evaluation, error study, M12 |
| AI labels for them | `9cb6947cb6684d13` | The same. Public on GitHub |
| 949 saved passages with scores | `2d757fabb718d110` | Error study, M12. 389 are planned for M11 review |
| 25 invented reasoning cases (M12) | `0f130ed77dceabc1` | Repairing the M12 experiment |
| Invented practice items (M11) | `33f18135e382cb79` | Training reviewers |
| 120 Wikimedia photo candidates | `7b395366aab33b5e` | **No result yet**, but an AI has viewed them and written notes. Usable only for picture-claim cases, after human approval, and not as "unseen" photos |
| Claims and files in the backend tests, demo files | In Git | Tests and demonstrations |

### Contamination risks

| Risk | What is known | Consequence |
|---|---|---|
| **The image model has met our photo sources** | Its author [lists](https://huggingface.co/Thermostatic/community-forensics-frontier-detector-2026-08) 6,000 ImageNet photos and OpenFake photos from LAION and Pexels for training, and LAION and Pexels photos again for tuning. Our core test has 444 ImageNet photos. **All 301 real photos of our calibration set are from LAION and Pexels** | The core figures and the calibration are not independent. False alarms were 1% on ImageNet, but 11% on DOCCI and on Reddit photos. This fits the overlap but does not prove it. No image list is published, so exact copies cannot be ruled out |
| **Fact-check search can return the answer** | The app asks Google's fact-check service. Public claim sets such as AVeriTeC are built from the same kind of fact-checks | Report results with and without this service. Prefer newly written claims |
| **Public labels and documents** | The 50 claims, their AI labels, the M12 document and its results are on GitHub | Labellers must not have read them. The app's web search could find them, so the project's own pages must be excluded |
| The stance model trained on FEVER | FEVER is made from Wikipedia facts. MultiNLI and ANLI were used too | Do not use FEVER, or sets derived from it (such as VitaminC), as a test. Report famous facts separately |
| Voice model's training is undocumented | Its base model's name mentions LibriSpeech, and it reports results on ASVspoof 2019 | Do not use LibriSpeech or ASVspoof 2019 as a test |
| Picture-claim model | Trained on an internal web collection | Overlap with web photos cannot be excluded. Prefer new photos |
| The developer knows the test | An AI assistant and the project owner have studied every error of the 50 claims | People who tune the app must not see test claims or labels before the run |
| Passages from the same event or page | Similar claims share evidence | Keep all claims about one event in one split |

## 3. Separation of data

| Split | Purpose | Who may see the labels | Rule |
|---|---|---|---|
| Training | Models are not trained in this project. The training sets of the models count here | Everyone | Never scored |
| Development | Finding errors, writing rules. **Everything in section 2** | Everyone | Any use allowed. Never called independent |
| Validation | Choosing cut-offs and calibrating | Developers | New data. Opened as often as needed |
| Independent test | One final measurement per frozen version | The data keeper only, until the run is finished | Opened once per registration. Each opening is logged |

1. **Split by group, not by file:** one speaker, original photo or video, event, claim topic or generator prompt stays in one split.
2. **Hold out whole sources.** At least one camera source, one generator family and one news topic appear only in the test.
3. **Compare with used data before accepting a file.**
   - Media: `evaluate.py check` compares them with the fingerprints of 3,409 used files. It finds exact copies and resized or recompressed pictures. It does not find cropped or mirrored pictures or re-encoded sound, so a person must check the origin.
   - Claims and passages: `evaluate.py check` stops at texts that share many words with used ones. It cannot see the same fact in other words, so a person also compares each new claim with the 50 claims and the test claims.
4. **Keep test data out of Git, the web and AI chat services** until the run is published. Use `research/datasets/benchmark/`, which Git ignores, and keep a second copy.
5. **A test set wears out.** Once results have led to a change, that set becomes development data. Run `evaluate.py register` and add it to section 2.

## 4. Data to collect

Every dataset needs a completed [dataset card](../research/benchmark/templates/dataset_card.md): source, licence, collection method, origin of labels, size, classes, limitations and contamination check.
Sizes are planning minimums, not descriptions of data that exists.

| Set | Minimum for the test split | Label must come from |
|---|---|---|
| Genuine photos | 500, at least 10 phones or cameras and 50 photographers, plus copies sent through messaging apps | The photographer's own statement and the original file |
| AI images | 50 for each of at least 8 current generators, in the same file types and sizes as the photos | Our own record of generator, version, date and prompt |
| Edited photos | 200 pairs of original and edit, reported apart from fully generated images | The editor's record |
| Genuine speech | 300 clips, 50 speakers, at least 3 languages, phone and noisy recordings | The speaker's statement and written consent |
| Synthetic speech | 50 clips for each of at least 6 generators, including cloning and conversion | Our own record |
| Genuine video | 100 originals from different people and phones | As for photos |
| Manipulated video | 100 for each type: face swap, lip sync, fully generated | Our own record, or the dataset's published method |
| Claims | 200, about 40 each of supported, contradicted, mixed, inconclusive and not verifiable. Include recent news, Indian topics and local events | Two people working separately from sources, a third settles differences |
| Passages | 400 from at least 60 of those claims, sampled from everything the app kept, not only what it used | Two people, with the [M11 rules](../research/review/RULES.md) |
| Fusion cases | 100 claims with media, including at least 20 true pictures used with a false claim and 20 with a missing part | Two people. Claim, media and "do they belong together" are labelled separately |

### Candidate public sources

Nothing was downloaded. **Stated** is what the publisher's page or public record said on 30 December 2026. It has to be read in full again before use.

| Dataset | Could serve as | Collection, labels, size as published | Licence stated | Problem |
|---|---|---|---|---|
| [DOCCI](https://huggingface.co/datasets/google/docci) | Genuine photos, validation | 10,000 to 100,000 rows | CC BY 4.0 | 197 of its photos are in our core test |
| [OpenFake](https://huggingface.co/datasets/ComplexDataLab/OpenFake) | **Not as a test** | Over 1 million rows | CC BY-NC 4.0 | The image model was trained and tuned on it |
| [Community Forensics Eval](https://huggingface.co/datasets/OwensLab/CommunityForensics-Eval) | **Not as a test** | 10,000 to 100,000 rows | CC BY-NC-SA 4.0 | Made by the base model's authors. Overlap not checked |
| [Deepfake-Eval-2024](https://huggingface.co/datasets/nuriachandra/Deepfake-Eval-2024) | Image, voice and video test | [Paper](https://arxiv.org/abs/2503.02857): 45 hours of video, 56.5 hours of audio, 1,975 images from social media and a detection platform, 52 languages. How labels were made: read the paper before use | CC BY-SA 4.0 | Access by application, with proof of related work. Material from 2024, so newer generators are missing. Rights of the original posters are unclear |
| [FLEURS](https://huggingface.co/datasets/google/fleurs) | Genuine speech in many languages | 100,000 to 1 million rows | CC BY 4.0 | Read sentences, not everyday speech |
| [MLAAD](https://huggingface.co/datasets/mueller91/MLAAD) | Synthetic speech | 100,000 to 1 million rows | CC BY-NC 4.0 | Access on request |
| [ASVspoof 5](https://zenodo.org/records/14498691) | Synthetic and converted speech | About 2,000 speakers, more than 20 attacks, crowdsourced | ODC-By on Zenodo | Its own LICENSE.txt must be read first |
| [FaceForensics++](https://github.com/ondyari/FaceForensics) | Face-swap video | Several published manipulation methods | Own terms of use | Access by application. Old methods, widely used for training |
| [AVeriTeC](https://fever.ai/dataset/averitec.html) | Claims, only without fact-check search | [Paper](https://arxiv.org/abs/2305.13117): 4,568 real claims from 50 fact-checking organisations | CC BY-NC 4.0 in its [repository](https://github.com/MichSchli/AVeriTeC) | The answers are on the web. Its labels do not match ours exactly |
| [SciFact](https://huggingface.co/datasets/allenai/scifact) | Science passages, validation | 1,000 to 10,000 rows | CC BY-NC 2.0 on Hugging Face | Science only |

**Recommendation:** make the main test ourselves and use public sets as a second, separately reported test. Only our own files have a known origin and generators that are current.
For each class distribution, record the real counts in the card. This table gives none, because they were not checked.

## 5. Measurement

General rules:

- One **primary figure** and one **target** per part, fixed in the registration. Everything else is secondary.
- Report every figure with its count and a 95% interval. Fewer than 30 items: give counts only.
- Never combine images, voice and video into one accuracy figure. Report every generator, language and condition.
- Files that could not be scored are listed, not dropped.

### Media

Positive means synthetic or manipulated. "Inconclusive" is not a flag, so it counts as missed in recall and is also shown separately.

| Figure | Note |
|---|---|
| False-positive rate, **primary together with recall** | A wrongly accused genuine file does the most harm |
| Recall and false-negative rate | For each generator |
| Precision and F1 | Depend on the mix of the set. Give precision also for 5% AI files, with the cautious version |
| Confusion matrix | Flagged, inconclusive, cleared |
| ROC AUC | For the score, only where both classes exist |
| Calibration error | Images only. The voice score is not calibrated |

### Claims and passages

| Figure | Definition |
|---|---|
| Outcome agreement, **primary: macro F1 over the five outcomes** | App outcome against the settled human label |
| False support, false contradiction | Share of claims without that label that received it |
| Passage relevance precision and recall | Counted passages that are evidence, and evidence that was counted. Direct only, and direct plus indirect |
| Support and contradiction | Precision, recall and F1 for each side |
| Quality of "inconclusive" | Precision and recall of the outcome, the share of decided claims (coverage), accuracy among decided claims, and whether two people find the shown reason true |
| Agreement between the people | Cohen's kappa and the plain share. It limits what the app can reach |

Research that did not finish is reported apart. Give results with and without fact-check search, and for famous facts apart from other claims.

### Fusion

| Question | Measure |
|---|---|
| How good is each part alone? | Each part on the same cases |
| Does combining help? | The assessment against the best single part and against a simple rule ("any concern"), on the same cases. Compare in pairs (McNemar's test) |
| What if a part is missing? | Run each case complete and again with one part removed. Count changed assessments, and cases where missing evidence made the app *more* certain |
| Is it honest about doubt? | Accuracy at each support level (none, weak, moderate, strong). It should rise. No probability is given, so there is no calibration error |
| False accusation | True picture with a true claim that still gets a concern |

### Intervals and sample size

Shares: Wilson intervals that count independent groups (speaker, original, event, claim), not records. F1, macro F1, AUC and media precision: whole groups resampled 2,000 times with a fixed seed.

| Items | Seen 0% | Seen 5% | Seen 50% | Seen 80% |
|---:|---|---|---|---|
| 50 | 0 to 7.1% | about 1 to 13% | 37 to 63% | 67 to 89% |
| 100 | 0 to 3.7% | 2.2 to 11.2% | 40 to 60% | 71 to 87% |
| 300 | 0 to 1.3% | 3.1 to 8.1% | 44 to 56% | 75 to 84% |
| 500 | 0 to 0.8% | 3.4 to 7.3% | 46 to 54% | 76 to 83% |
| 1,000 | 0 to 0.4% | 3.8 to 6.5% | 47 to 53% | 77 to 82% |

These are computed widths, not results. With 40 claims per outcome, the figure for one outcome stays rough.

## 6. Running it

1. Freeze the code: commit, clean `git status`, note the commit.
2. Complete the dataset cards. The data keeper runs `evaluate.py check` and `freeze`.
3. Commit the [registration](../research/benchmark/templates/registration.md) with the full SHA-256 of the dataset **before** opening the labels.
4. `evaluate.py score` adds the line to `research/benchmark/test_use_log.csv` itself, before it counts anything.
5. Run without labels where possible. For claims, the keeper scores the answers.
6. Save raw records, the [run record](../research/benchmark/templates/run_record.md) and, for claims, a copy of the database with all passages. Web results change daily, so only a replay of saved passages is exactly repeatable.
7. Publish everything, including failures and departures from the plan.

### Versions to record

| Item | Value today |
|---|---|
| Image and video frames | `Thermostatic/community-forensics-frontier-detector-2026-08@16db1352`, flag from 0.8, clear to 0.2 |
| Voice | `Gustking/wav2vec2-large-xlsr-deepfake-audio-classification@f7050b58`, flag from 0.85 |
| Picture-claim match | `google/siglip2-base-patch16-224@75de2d55` |
| Relevance | `sentence-transformers/all-MiniLM-L6-v2@1110a243`, from 0.35 |
| Stance | `MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli@6f5cf0a2`, from 0.7 |
| Sentences and names | spaCy `en_core_web_sm` 3.8.0 |
| Rules | `claim-rules-3`, `cef-baseline/1`, source list version saved with each claim run |
| Seeds | Checks and rules use none. Sampling and resampling: 19, unless registered otherwise |
| Environment | Windows 11, Python 3.11, packages in `backend/requirements.txt`. Save `pip freeze` |
| Computer | RTX 3050 Laptop, 4 GB (driver 616.56), 16 GB memory |

**Resources:** 200 claims take about 3 to 4 hours at the earlier median of 68 seconds, and about 400 Tavily searches (two per claim). Check the quota first. Run nothing else heavy. Keep media on D:, because C: is nearly full.

### Commands

These work today for media:

```powershell
$py = "backend\.venv\Scripts\python"
& $py research\experiments\media_eval.py --self-test
& $py research\experiments\media_eval.py check  research\datasets\benchmark\media\manifest.csv
& $py research\experiments\media_eval.py score  research\datasets\benchmark\media\manifest.csv --split test --out research\datasets\benchmark\media\records.csv
& $py research\experiments\media_eval.py report research\datasets\benchmark\media\records.csv --out research\benchmark\results\<name>.json
```

`media_eval.py` runs the media models. Its records are the answers for `evaluate.py`, which scores all four kinds (section 9).
**There is no command yet that collects the app's answers for claims, passages and fusion cases** (section 7).

## 7. Before a benchmark can begin

Nothing below is done unless it is ticked.

**Already in place**

- [x] Media evaluation with checks for labels, licences, groups and copies
- [x] List of used data with fingerprints
- [x] Folders, empty tables and forms
- [x] One tool that checks and scores new claims, passages, fusion cases and media, with tests
- [x] Intervals that respect groups, versions, a log of test openings and a comparison with used data

**People**

- [ ] A data keeper who does not tune the app
- [ ] Two labellers and a third person to settle differences, none of whom has read the public labels or M12
- [ ] M11 finished, so that the labelling rules are proven in practice

**Data**

- [ ] New media with known origin, licence and consent, with a completed card for each set
- [ ] About 200 new claims, written after the rules are frozen and kept private
- [ ] Passages and fusion cases labelled by two people
- [ ] New validation data, if any cut-off is to change first
- [ ] Every item compared with section 2
- [ ] A verified second copy outside this computer

**Tools still to build, each with a test**

- [ ] Collecting the app's answers for new claims, passages and fusion cases, with the evidence saved, and runs with a part removed
- [ ] A way to exclude the project's own pages from search results during the test

**Decisions**

- [ ] Freeze the method. Decide first whether any M12 change goes in
- [ ] Primary figures and targets, written before the test
- [ ] Permission to store and quote passages and fact-checks under the services' terms
- [ ] Search quota and running time
- [ ] Registration committed

Media can be tested first, because its answers can already be collected. Claims have to wait for M11 and the tools above.

## 8. What may be said

| Situation | Allowed wording |
|---|---|
| Today | "Measured on development data", "provisional", "not independently tested" |
| After a registered run | The figure with its count, interval, date, version and test set |
| Never | "Accurate" or "validated" in general, one figure for the whole app, or a result on section 2 data called independent |

## 9. The evaluation tool

[evaluate.py](../research/benchmark/evaluate.py) compares **saved** answers of the app with labels made by people. It runs no model and no search, and it changes nothing in the app.

### Commands

```powershell
$py = "backend\.venv\Scripts\python"
& $py research\benchmark\evaluate.py check  <dataset folder> --out <new audit.json>
& $py research\benchmark\evaluate.py freeze <dataset folder>
& $py research\benchmark\evaluate.py score  <dataset folder> --split validation --predictions <answers.csv> --out <new result.json>
& $py research\benchmark\evaluate.py score  <dataset folder> --split test --predictions <answers.csv> --out research\benchmark\results\<name>.json `
      --registration research\benchmark\registrations\<plan>.md --opened-by <code> --reason "<why>"
& $py research\benchmark\evaluate.py register <dataset folder> --used-for "<what it changed>"
```

`check` lists every problem and stops with an error if there is one. Problems stop `freeze` and `score`. Notes do not.

### Input: the dataset folder

Copy the empty files from [templates](../research/benchmark/templates/). Keep real sets in `research/datasets/benchmark/`.

| File | Content |
|---|---|
| `dataset.json` | Name, version (1.0.0), kind (`claims`, `passages`, `fusion`, `media`), purpose (`independent` or `synthetic`, which means invented for a test), source, licence, how it was collected, who made the labels, whether the labellers saw public labels or app answers, who prepared it |
| `records.csv` | One line per record. Start from `claims.csv`, `passages.csv`, `fusion_cases.csv` or `media_manifest.csv` |
| `media.csv` | Fusion only, if a case has media: the files, in the format of `media_manifest.csv` |

| Column | Rule |
|---|---|
| `id` | Used once |
| `split` | `train`, `validation` or `test` |
| `group` | Needed. The event, topic or original source. Several are separated by `;` |
| `label` | Claims: the five outcomes. Passages: the six M11 answers. Fusion: the six assessments of `fusion.py`. Media: genuine, synthetic, manipulated. The first three kinds also allow `cannot_decide` |
| `label_1`, `label_2`, `labeller_1`, `labeller_2` | What each person chose alone, and their codes. Must be two people |
| `settled_by` | Needed if the two differ |
| `label_basis` | Needed: how the label is known |
| `similar_checked` | Optional. The reason why a similar text is still a different case |
| `mismatch`, `origin` | Passages, optional: `none`, `subject`, `event` or `date`, and a shared name for passages that repeat one report |
| `media_types`, `media_ids` | Fusion: separated by `;`, empty if there is no media |

### Input: the answers

A table and a card with the same file name (`x.csv` and `x.json`). The card names when the answers were made, the code commit, the models and the configuration.

| Kind | Columns |
|---|---|
| Claims | `id`, `prediction`, optional `research_complete` (`yes` or `no`) |
| Passages | `id`, `prediction`, optional `independence_group` (what the app joined as one source) |
| Fusion | `id`, `variant` (`complete`, or for example `without_audio`), `prediction`, `support_level`, `claim_outcome`, `media_verdict`, `match` (`related`, `unrelated`, `unclear`) |
| Media | The records that `media_eval.py score` writes |

### Output

A JSON file and a readable page with the same name. Existing files are never overwritten, and the inputs are never changed.

| Part | Content |
|---|---|
| `status` | Independent test, validation, or **SYNTHETIC** |
| `dataset`, `answers`, `run` | Versions, fingerprints, models, configuration, tool version, code commit, seed, time, computer |
| `counts`, `excluded`, `notes` | Records scored, and every record left out with its reason |
| `agreement_between_people` | Share and Cohen's kappa of the first labels. Not for media |
| `figures`, `definitions` | The figures below, and what each means |
| `records` | Id, group, label and answer. No texts, because results are public |

### Figures

A share is given as value, count, number of records, number of groups and 95% range. "Few" marks fewer than 30 records.

| Kind | Figures |
|---|---|
| Claims | Confusion matrix, accuracy, macro F1, and for each outcome precision, recall, F1 and how often it was given wrongly. Coverage, accuracy when decided, accuracy by topic |
| Passages | Relevance precision and recall, share kept out, and support, contradiction or neither with precision, recall and F1. All twice: only direct evidence counts, or indirect too. Direct against indirect, passages counted despite a wrong subject, event or date, and whether copies of one report were joined |
| Fusion | As for claims, over six assessments. Accuracy by parts present (picture, sound or video with a claim, several media, no media). Warnings compared with each single part and with "any part warns" (McNemar's exact test, only if no cases are related). With a part removed: changed, or more certain with less evidence. Coverage and accuracy at each support level. The confusion matrix shows contradictory and insufficient evidence |
| Media | The figures of `media_eval.py` for each media type, with group-wise ranges, by generator and by source |

- No records means no figure, not zero.
- Resampled ranges need at least 10 groups, and are left out if every draw gives the same value.
- Counting a group as one observation is cautious: ranges are wider than they may need to be.
- Accuracy is also given with missing answers counted as wrong.
- **Inside the `figures` part of media, the ranges come from `media_eval.py` and treat files as independent.** Quote the ranges next to it instead.

### Validation and protection against leaks

| Check | Result |
|---|---|
| Missing or invalid field, label or split, too many cells in a line, no records | Stops |
| Labels made by an AI, by one person, or by people who had seen public labels or app answers | Stops |
| The same id twice, the same claim twice, the same passage from the same page twice | Stops |
| Claims that share 60% of their words | Stops until a person writes a reason in `similar_checked` |
| Similar passages in one set | Note. They form one group |
| Related records in different splits, also through a shared claim, media file or a chain of groups | Stops |
| Text or media that was used in development, or a set registered as used | Stops. Merely similar text can be allowed with `similar_checked`, identical text cannot |
| A list of used data cannot be read | Stops, because nothing can be compared |
| A frozen version has other content | Stops |
| Real data in a folder that Git would publish | Stops |
| Test split | Needs a frozen version, a committed and unchanged registration that names the SHA-256, a code and a reason. Each opening is logged, and the result says how many came before |
| Invented data | Marked SYNTHETIC. Cannot be frozen, registered or saved in `results/` |

Registers in Git: `used_data.json`, `used_media.csv` (fingerprints only), `dataset_versions.csv`, `test_use_log.csv`.

**What it cannot find:** the same fact in other words, cropped or mirrored pictures, re-encoded sound, wrong group names, or false statements in `dataset.json`. Pictures that people uploaded to the app, and videos made for prototypes, are not in the list of used media.
The full check needs the development files of this computer. On a fresh copy of the repository, text sets are refused, because the saved passages are not in Git.
The log is honest only if everyone uses the tool: a person who has the labels can also count without it.

### Test results

30 December 2026. **These tests show that the tool counts correctly. They say nothing about the app.**

- 37 new tests on invented records in temporary folders: [test_benchmark.py](../backend/tests/test_benchmark.py). Expected counts were worked out by hand, and Wilson intervals agree with SciPy.
- Whole backend suite: 386 passed.
- The 50 development claims, presented as a new test set, were refused, all 50 of them.
- `test_use_log.csv`, `dataset_versions.csv` and `results/` are still empty.
