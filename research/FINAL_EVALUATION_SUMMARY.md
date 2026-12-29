# Final evaluation summary

Status on 29 December 2026. Every model is a pretrained model used as published. **TruthLens AI trained no model.** Only score cut-offs and one calibration curve were fitted.

## How far each result can be trusted

| Part | Evidence | Trust |
|---|---|---|
| AI-image detector | Benchmark on 2,500 labelled test images | Measured. Read the caveats below |
| Claim engine | 50 claims, labels checked by an AI only | Provisional, not human-validated |
| Image-claim match | Development check on 91 captioned photos | Development figure |
| Video frame check | Two short test clips made from dataset images | Works; accuracy unknown |
| Audio check | Development check on 100 clips | Works; missed all 40 modern AI voices tested |
| Evidence fusion (CEF) | Unit tests and eight complete runs on 29 December, using four inputs | Works; accuracy unknown |

## AI-image detector

OpenFakeTiny test splits, RTX 3050. "Flagged" means a calibrated score of 80% or more.

| | Core (1,250 images) | Reddit (1,250 images) |
|---|---:|---:|
| ROC AUC | 0.977 | 0.892 |
| AI images flagged | 81.3% | 65.5% |
| Real images wrongly flagged | 3.9% | 10.9% |

- The core figures are probably optimistic, because the model's author trained on related data. The Reddit figures are the better guide.
- On recompressed Reddit images, only 52.5% of AI images are flagged.
- Details: [README.md](README.md).

## Claim engine

- 43 of 50 correct (86.0%; 95% interval 73.8% to 93.0%).
- 35 of the 42 researched claims correct (83.3%; 95% interval 69.4% to 91.7%).
- No false claim was called supported. One claim was wrongly called contradicted.
- The claims are mostly famous facts, so expect lower accuracy on real posts.
- Details: [provisional_evaluation_report.md](results/provisional_evaluation_report.md). The results were not changed after the run.

## Image-claim match (SigLIP 2)

The cut-offs were fitted on 92 captioned real photos and checked on 91 others from the same set.

| Checked photos paired with | Related | Unclear | Unrelated |
|---|---:|---:|---:|
| Their own caption | 100% | 0% | 0% |
| Another photo's caption | 0.8% | 4.6% | 94.6% |

This is an easy test: the wrong captions describe quite different scenes. It does not measure subtle mismatches, such as the right kind of place in the wrong city.
"Related" means the same topic and never confirms a place or date.

## Video frame check

- A clip of 36 real dataset images: 0 of 12 sampled frames flagged.
- A clip of 36 AI images: 8 of 12 flagged, result "likely AI".
- These are slideshows, not filmed footage. **Face swaps and lip-sync edits were not tested.**

A filmed waterfall clip was also tried once: 0 of 12 frames flagged.

A dedicated face model was tested and rejected; the script for this comparison was not kept. On the same 566 images with a face (450 AI, 116 real):

| Model | ROC AUC |
|---|---:|
| `prithivMLmods/Deep-Fake-Detector-v2-Model` (rejected) | 0.575 |
| Existing image detector (used) | 0.982 |

## Audio check

100 clips, scored with the final cut-off of 0.85:

| Clips | Flagged as synthetic | Inconclusive |
|---|---:|---:|
| Real speech (LibriSpeech), 40 | 0 | 40 |
| Older computer voices (Windows SAPI), 20 | 12 | 8 |
| Neural voices (Meta MMS), 40 | **0** | 40 |

- **The check missed all 40 modern AI voices tested.** They came from one voice generator (Meta MMS); others were not tested. The app therefore never calls a voice genuine.
- The cut-off was raised from 0.7 to 0.85 on these same clips, because 3 real clips were wrongly flagged. The zero false alarms are not an independent result.
- `MelodyMachine/Deepfake-audio-detection-V2` was rejected: it caught 0 of the 40 neural voices. The script for this comparison was not kept.

## Evidence fusion

Eight complete runs on 29 December, using four inputs:

| Input | Runs | Assessment each time |
|---|---:|---|
| Photo with two claims, one of them false | 3 (one on the CPU) | Sources contradict the claim |
| Filmed waterfall video with one claim | 2 | Not enough evidence to decide |
| Speech recording with one false claim | 2 | Sources contradict the claim |
| Three images without a claim | 1 | Not enough evidence to decide |

These runs show that the rules work from start to finish and gave the same result when repeated. They do not measure accuracy: the inputs were picked by hand and are too few.

Fusion has not been evaluated on labelled cases or compared with any other method. **No claim is made that it performs better than existing approaches.**

## Software tests

| Check | Result |
|---|---|
| Backend tests | 131 passed |
| Frontend tests | 13 passed |
| Type check and production build | Passed |
| Photo with two claims, live sources, in a browser | Completed in 42 s, 24 sources |
| Filmed video with one claim | Completed in 17 s, no frame flagged |
| Speech recording with one claim | Completed in 16 s |
| Damaged, empty and unsupported uploads (6 files) | All refused with a clear error |
| All research providers unreachable | Run ends as "partial" after 2 attempts, no sources invented, image checks still finish |
| API restart | Saved runs unchanged |
| CPU only | Same verdicts as the GPU on the four files compared (two photos, one computer voice, one AI-image clip). Not tested more widely. The photo case took 39 s |
| Memory after two runs on 28 December | 1.9 GB GPU memory in use, about 3.3 GB RAM for the API |

The video, audio and image-claim checks were run again on 29 December with the same counts. How to repeat them: [REPRODUCIBILITY_AND_EVIDENCE_REPORT.md](REPRODUCIBILITY_AND_EVIDENCE_REPORT.md).
