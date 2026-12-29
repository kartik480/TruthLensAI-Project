# 48-hour execution tracker

Updated 29 December 2026. The project owner approved the changes for commit.

| Milestone | Status | Next action |
|---|---|---|
| 4 Image understanding | Working prototype | Human-checked image-claim pairs |
| 5 Evidence fusion (CEF) | Working prototype | Evaluate on labelled cases |
| 6 Agents (LangGraph) | Working and tested | None for the demo |
| 7 Video | Frame-based prototype | Test on face-swap footage |
| 8 Audio | Prototype, missed all 40 modern AI voices tested | Find a better model |
| 9 Graph and provenance | Working prototype | None for the demo |
| 10 Dashboard and reports | Working and tested | None for the demo |
| Final validation | Done | Run the examples once on the demo laptop |
| Final documents | Done | Review by the team |
| Image audit | AI inspection done, 17 images unresolved | Human review |
| Licence audit | Done; project code is Apache-2.0 | None for the demo |
| Reproducibility | Audio, video and image-claim checks rerun, same counts | Human check of the claim labels |

## Details

| Milestone | Completed | Test results | Remaining or blocked |
|---|---|---|---|
| 4 | SigLIP 2 match (related, unrelated, unclear), date and place hints, API, page | Own caption 100% related; wrong caption 94.6% unrelated (91 photos) | Subtle mismatches untested. Dataset waits for human approval |
| 5 | Normalizing, relationships, conflicts, missing evidence, six outcomes | Unit tests pass | No labelled cases, so no accuracy figure |
| 6 | Master and six agents, two attempts each, saved steps, resume | Provider outage ends as "partial" with no invented sources | None |
| 7 | Upload check, 12 frames, faces, scores, suspicious frames | 0 of 12 frames flagged in a real-image clip, 8 of 12 in an AI-image clip | No motion analysis. One filmed clip tried; face swaps untested. One candidate model is access-restricted |
| 8 | Conversion, measurements, waveform, pretrained detector | Flagged: 0 of 40 real, 12 of 20 older voices, 0 of 40 neural voices | Detector missed all 40 modern AI voices |
| 9 | Interactive graph from saved records, metadata, repeated files | Unit tests and real runs | Place check needs GPS data in the file |
| 10 | One workflow from upload to downloadable report | 13 frontend tests, type check and build pass; pages viewed at desktop and phone width | Research lab and Settings are not built and are hidden from the menu |

All 131 backend tests pass. Full results: [FINAL_EVALUATION_SUMMARY.md](../research/FINAL_EVALUATION_SUMMARY.md).

## Not done

- Human check of the 50 claim labels.
- Human review of the 120 candidate images. All decisions stay `pending`.
- Tests with current commercial AI voices, voice clones and face-swap videos.

## Plan

- **30 December:** submission. Checklist: [FINAL_SUBMISSION_READINESS_REPORT.md](FINAL_SUBMISSION_READINESS_REPORT.md).
