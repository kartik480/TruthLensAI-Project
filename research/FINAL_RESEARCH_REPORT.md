# TruthLens AI: final research report

29 December 2026

## Summary

TruthLens AI helps a person investigate a suspicious post. It checks images, video, audio and text claims, compares them with each other and with real sources, and explains what it found and what is missing.

It is a working prototype. The image detector is benchmarked and the claim engine has a provisional evaluation. The other parts have only been checked on small development samples. Figures: [FINAL_EVALUATION_SUMMARY.md](FINAL_EVALUATION_SUMMARY.md).

## What is finished and what is not

| Status | Parts |
|---|---|
| **Completed and tested** | Upload and validation, image authenticity check, claim extraction and source research, storage, investigation dashboard, reports |
| **Working prototypes** | Image-claim match, evidence fusion, agent workflow, provenance checks, evidence graph, frame-based video check, audio check |
| **Not validated** | Accuracy of fusion, video, provenance checks and image-claim match on real misleading posts; claim accuracy on human-checked labels |
| **Proposed research** | Learned fusion, comparison with baselines, ablations, a 360-pair image-claim dataset, temporal video analysis |

## Research question

Can separate, imperfect checks be combined so that a person sees where they agree, where they conflict and what is missing, without a single misleading score?

The prototype shows one way to do this. It does not yet show that this leads to better decisions.

## Method

1. **Check each item separately.** Image authenticity, image-claim match and claim research stay separate, because a real photo can carry a false claim.
2. **Use only retrieved evidence.** Passages come from Wikipedia, Tavily web search and Google Fact Check. No language model writes findings, and the report refuses any finding that cites a source that is not stored.
3. **Count independent sources.** Copies of one story count once. Unknown, user-generated and preprint sources do not count toward a verdict.
4. **Combine with fixed rules.** See below.
5. **State uncertainty in words.** No overall probability is shown, because no labelled data exists to calibrate one.

### Cross-modal Evidence Fusion (CEF)

| Step | What it does |
|---|---|
| Normalize | Turns every result into a finding with a signal and a strength |
| Relate | Marks findings about the same file or claim that support or conflict with each other |
| Assess | Picks one of six outcomes by fixed rules |
| Explain | Lists the findings used, reasons for uncertainty and missing evidence |

The outcomes are: sources contradict the claim, media shows signs of AI generation, media may not belong with the claim, the evidence conflicts, sources support the claim with no media concern, and not enough evidence.
Support is none, weak, moderate or strong. Agreement between different checks raises it, and missing checks cap it at moderate.

## Models

All are pretrained and pinned to a fixed revision, except spaCy, which is a pinned package.

| Model | Used for | Licence |
|---|---|---|
| Community Forensics ViT-S/16, 2026 fine-tune (`Thermostatic/community-forensics-frontier-detector-2026-08`) | AI-image check, video frames | MIT |
| `google/siglip2-base-patch16-224` | Image-claim match | Apache-2.0 |
| `Gustking/wav2vec2-large-xlsr-deepfake-audio-classification` | Synthetic-voice check | Apache-2.0 |
| YuNet (`opencv/face_detection_yunet`) | Finding faces in frames | MIT |
| `MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli` | Does a passage support or contradict a claim | MIT |
| `sentence-transformers/all-MiniLM-L6-v2` | Relevance and duplicate passages | Apache-2.0 |
| spaCy `en_core_web_sm` | Sentences and names | MIT |

Sources, training data and duties: [licence audit](MODEL_AND_DEPENDENCY_LICENSE_AUDIT.md).

Two other detectors were tested and rejected because their published accuracy did not hold on our samples. The evaluation summary has the figures.

## Datasets

| Dataset | Use | Licence |
|---|---|---|
| OpenFakeTiny | Image benchmark, match cut-offs, video test clips | Parent dataset is CC BY-NC 4.0. Evaluation only, not shipped |
| 50-claim set (own) | Provisional claim evaluation | Written for this project; labels not human-checked |
| LibriSpeech sample, 40 clips | Real speech for the audio check | Not shipped; check its licence before reuse |
| 60 generated voice clips | Synthetic speech for the audio check | Not shipped. The 40 MMS clips come from a CC BY-NC 4.0 model |
| 120 Wikimedia Commons candidates | Planned image-claim dataset | Licence differs per file, some unresolved. **Not used in any result** |

What can be repeated and how: [reproducibility report](REPRODUCIBILITY_AND_EVIDENCE_REPORT.md).

## Limitations

- **Not a verdict.** A person must review each result.
- **English only**, and claims are split by simple rules.
- **Audio:** none of the 40 modern neural voices was caught.
- **Video:** single frames only. Motion, lip sync and changes between frames are not examined, so this is not full deepfake detection.
- **Video sound:** it goes through the same audio check, with the same weakness.
- **Image-claim match:** finds different topics, not a wrong date or city.
- **Place and date checks** need metadata, which most shared images have lost.
- **Source reading:** the text model sometimes files a passage as supporting or contradicting when it does neither.
- **No login.** The app must stay on the local computer.

## Next steps

1. Have a person check the 50 claim labels, then repeat the evaluation.
2. Finish the image-claim dataset with human approval and clear licences.
3. Label complete cases, then compare CEF with single checks and simple voting.
4. Replace the audio model and test it on current voice generators.
5. Test video on real face-swap footage and add a temporal model.
