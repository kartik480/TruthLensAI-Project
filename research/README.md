# Image detector evaluation

Measured 2026-12-22 on an RTX 3050 Laptop GPU. Full numbers: `results/image_detector_eval.json`.

## Data

[OpenFakeTiny](https://huggingface.co/datasets/ComplexDataLab/OpenFakeTiny), 3,125 images. The parent OpenFake
dataset is CC BY-NC 4.0, so it is used for evaluation only and is not shipped.

| Split | Real | AI | Use |
|---|---|---|---|
| core validation, second shard | 301 | 324 | Calibration only |
| core test | 641 | 609 | Benchmark (real images from ImageNet and DOCCI) |
| reddit test | 230 | 1,020 | Images as people post them |

Each image is scored as published and "recompressed" (768 px longest side, JPEG quality 60).

## Comparison (ROC AUC)

| Model | License | Weights | Core | Core recompressed | Reddit | Reddit recompressed |
|---|---|---|---|---|---|---|
| **Community Forensics, 2026 fine-tune** (chosen) | MIT | 87 MB | **0.977** | **0.968** | 0.892 | **0.861** |
| Community Forensics, original | MIT | 87 MB | 0.912 | 0.828 | 0.742 | 0.696 |
| haywoodsloan Swinv2-L | Apache-2.0 | 780 MB | 0.934 | 0.880 | **0.897** | 0.858 |
| Ateeqq SigLIP2 | Apache-2.0 | 371 MB | 0.884 | 0.893 | 0.883 | 0.844 |

Chosen: `Thermostatic/community-forensics-frontier-detector-2026-08`. Best or within 0.005 everywhere, a ninth of the
size of its closest rival, and its training data and failures are documented.

## Verdicts

Scores are Platt-calibrated on validation with both classes weighted equally. At 80% or more the app says
"likely AI", at 20% or less "no strong sign", otherwise "inconclusive".

| | Core | Core recompressed | Reddit | Reddit recompressed |
|---|---|---|---|---|
| AI images flagged (recall) | 81.3% | 71.3% | 65.5% | 52.5% |
| Real images wrongly flagged | 3.9% | 2.0% | 10.9% | 5.2% |
| AI images shown as "no strong sign" | 4.6% | 9.2% | 12.0% | 20.6% |
| Inconclusive | 11.4% | 13.5% | 21.4% | 25.3% |
| Precision | 95.2% | 97.1% | 96.4% | 97.8% |
| F1 | 0.877 | 0.822 | 0.780 | 0.684 |
| Calibration error (ECE) | 0.033 | 0.062 | 0.165 | 0.252 |

## Caveats

- **The core numbers are probably optimistic.** The model's author trained on ImageNet and other OpenFake images. Overlap
  with this test set was not checked. The Reddit numbers are the better guide.
- Reddit precision is inflated because 82% of that split is AI. Calibration is poor there: treat scores as rankings.
- The 80/20 cutoffs replaced a narrower band after the first test results left too few images inconclusive.
  They are round numbers, not tuned, but the verdict table is not a fully untouched test.
- The Reddit false-alarm rate rests on 230 real images.
- The 3.9% false-alarm rate on core averages 1% on ImageNet and 11% on DOCCI. One calibration image is also in the Reddit test set.
  Details: [M15](../docs/M15_MEDIA_FORENSICS.md).

To test images, voices or videos on new labelled files, use `experiments/media_eval.py`.

## Forensic signals

As AI detectors the signals fail: noise outliers AUC 0.49 and 0.48, compression outliers 0.44 and 0.47, spectral peak
0.28 and 0.73 (it reverses between splits). They are shown as places to look and never affect the verdict.
12 to 20% of real test images have a noise outlier and 20 to 24% a compression outlier. For splicing, only a synthetic
unit test exists; accuracy on real edited photos has not been measured.

## Reproduce

Place the three parquet files in `datasets/openfake-tiny/` (`core-test`, `reddit-test`, `core-validation`) and each model's
files in `storage/models/bakeoff/` (`cf`, `frontier`, `ateeqq`, `haywood`). From `experiments/`, with
`research/requirements.txt` installed, about 25 minutes and 2.6 GB of GPU memory:

```powershell
$py = "..\..\backend\.venv\Scripts\python"
"core-test","reddit-test","core-validation" | % { & $py score_image_detectors.py $_ }
& $py summarize_image_scores.py frontier    # also writes the backend's calibration.json
```

# Claim evaluation set (`claim_eval.csv`)

**No human-validated accuracy has been measured.** No person has checked the 50 labels yet, and without
`--provisional`, `eval_claims.py` refuses to run until someone has.

## Provisional evaluation (AI-checked labels, not human-validated)

Run on 28 December 2026 with all three providers and no provider failures. Do not quote these figures as human-validated accuracy.

| | Correct | 95% interval |
|---|---|---|
| All 50 claims | 43 (86.0%) | 73.8% to 93.0% |
| The 42 claims that were researched | 35 (83.3%) | 69.4% to 91.7% |

No false claim was called supported; one claim was wrongly called contradicted. The main cause of error was the stance model misreading passages.
The claims are mostly famous, easy facts, so expect lower accuracy on real posts.
Every error, the full metrics and recommendations: [provisional_evaluation_report.md](results/provisional_evaluation_report.md).

## About the set

[claim_eval_review.csv](claim_eval_review.csv) is an automated review of every row, not a human check. The original file is unchanged.
Columns: issue, a candidate source (Wikipedia page and fixed revision), its last-edit date, and whether the key term was found there.

To check the labels, open [claim_review.html](claim_review.html) in a browser. It shows each claim with its label and source, and downloads
an updated `claim_eval.csv` to replace this one. The evaluation refuses to run until the file passes `eval_claims.py --validate`: all 50 claims present once, allowed labels, sources kept, every row `human_checked = yes`, and `claim_eval.original.csv` unchanged.
A run that ends as `partial` can be continued with `--resume <partial file> --out <new file>`: finished claims are kept, the rest are researched again.

`--provisional` uses [claim_eval.ai_checked.csv](claim_eval.ai_checked.csv): the same claims with labels and sources checked by an AI only.
`human_checked` stays `no` there. Its results are provisional and must not be reported as human-validated.

| Finding | Rows (line in the CSV) |
|---|---|
| Labels that look wrong | None |
| No source URL although supported or contradicted | 28 rows in total, marked in `missing_source_url` |
| Needs context | 14 (standard pressure), 37 (vaccines and autism: CDC page changed in 2025), 49 (which tower) |
| Ambiguous label | 42, 43 (true if any one shop or farmer fits), 48 (a forecast can exist), 51 (a question) |
| Cannot be checked by anyone | 38, 39, 40, 41 (nothing named, or no reference date) |

Limits of the set itself:

- Rows 2, 6, 10, 14, 37, 47 and 48 also appear in the backend tests, so their classification is not independent evidence.
- The facts are famous and easy; there is no "mixed" row and no recent news. Good results would not carry over to real posts.
- With 18 rows per main label, one error moves that label's accuracy by 5.6 points.
- Report results for verifiable claims apart from opinions and predictions (`by_category`), which never reach research.

## Human review of claims and passages

`review/review.py` records what two people decide about the 50 claims and 389 saved evidence passages.
`experiments/eval_passages.py` then scores the app's saved answers against those labels, offline. **No review has been
done yet.** Steps: [HUMAN_REVIEW_GUIDE.md](HUMAN_REVIEW_GUIDE.md).
