# Final submission readiness report

29 December 2026. For the team and hackathon judges.

**The prototype is ready to demonstrate. No blocking software problem is known.** The code is licensed under Apache-2.0. Before submission, the team should finish the open items in section 12.

| Label | Meaning |
|---|---|
| VERIFIED | Checked directly against code, test output or reliable documents |
| MEASURED | Backed by a documented experiment |
| PROVISIONAL | A result exists but needs more validation |
| UNVERIFIED | Not enough evidence |
| NOT IMPLEMENTED | Does not exist |

## 1. Project overview

TruthLens AI helps a person investigate a suspicious post. It checks images, video, audio and text claims, researches the claims in real sources, and shows where the evidence agrees, conflicts or is missing. It supports a human investigator and does not replace one.

## 2. Milestones

| # | Milestone | Works | Accuracy |
|---|---|---|---|
| 1 | Setup, upload, dashboard | VERIFIED | Not applicable |
| 2 | Image detection | VERIFIED | MEASURED |
| 3 | Claim engine | VERIFIED | PROVISIONAL |
| 4 | Image-claim match | VERIFIED | MEASURED on a small, easy sample |
| 5 | Evidence fusion (CEF) | VERIFIED | UNVERIFIED |
| 6 | Agents | VERIFIED | Not applicable |
| 7 | Video, single frames only | VERIFIED | MEASURED on two clips only. Motion and lip-sync analysis: NOT IMPLEMENTED |
| 8 | Audio | VERIFIED | MEASURED on 100 clips. Missed all 40 modern AI voices tested |
| 9 | Evidence graph and provenance | VERIFIED | UNVERIFIED for the date and place checks |
| 10 | Dashboard and reports | VERIFIED | Not applicable |

The Research lab and Settings pages are NOT IMPLEMENTED and no longer appear in the menu.

## 3. Architecture and technology

React, Vite and Tailwind in the browser; FastAPI, SQLAlchemy and SQLite behind it; LangGraph for the agents; PyTorch and Transformers for the models. Everything runs on one laptop. Details: [FINAL_SYSTEM_ARCHITECTURE.md](FINAL_SYSTEM_ARCHITECTURE.md).

## 4. Core AI capabilities

- Scores how likely an image is to be AI-generated.
- Tells whether a picture and a claim share a topic.
- Splits text into statements, finds sources, and judges whether they support or contradict each statement.
- Checks video frames, and checks speech for signs of a synthetic voice.
- Combines the findings with fixed, visible rules.

All models are pretrained. **None was trained in this project.**

## 5. Evaluation results

| Result | Status |
|---|---|
| Image detector on Reddit images: flags 65.5% of AI images and wrongly flags 10.9% of real ones | MEASURED |
| Claims: 43 of 50 correct. No person has checked the labels | PROVISIONAL |
| Image-claim match, 91 photos: 100% of own captions related, 94.6% of wrong captions unrelated | MEASURED, development check |
| Video: 0 of 12 frames flagged in a real-image clip, 8 of 12 in an AI-image clip | MEASURED, development check |
| Audio: flagged 0 of 40 real voices, 12 of 20 older computer voices, 0 of 40 modern AI voices | MEASURED, development check |
| Evidence fusion | UNVERIFIED |

More: [FINAL_EVALUATION_SUMMARY.md](../research/FINAL_EVALUATION_SUMMARY.md).

## 6. Reproducibility

The image-claim, video and audio checks were run again and gave the same counts. The image-detector and claim figures were recalculated from saved results. Two figures about rejected models cannot be repeated.
More: [REPRODUCIBILITY_AND_EVIDENCE_REPORT.md](../research/REPRODUCIBILITY_AND_EVIDENCE_REPORT.md).

## 7. Licences

All seven models have a published MIT or Apache-2.0 licence (VERIFIED). Some training data has non-commercial terms. The bundled video libraries need a check before the app is shipped as a package (UNVERIFIED). The project's own code is licensed under [Apache-2.0](../LICENSE); models, datasets and other outside material keep their own licences.
More: [MODEL_AND_DEPENDENCY_LICENSE_AUDIT.md](../research/MODEL_AND_DEPENDENCY_LICENSE_AUDIT.md).

## 8. Test results

| Check | Result |
|---|---|
| Backend tests | 131 of 131 passed |
| Frontend tests | 13 of 13 passed |
| Type check and production build | Passed. One script file is larger than recommended (790 KB) |
| Image, video and audio cases in a real browser | Completed in 42 s, 17 s and 16 s |
| CPU only, image case | Completed in 39 s with the same outcome. Only this case and three other files were compared with the GPU |
| Restart | All saved investigations kept |
| 9 menu pages, 1 hidden page and 2 error pages, at desktop and phone width | No page overflowed |
| Unsupported, damaged and oversized files | Refused with a clear message |
| No internet for research (tested 28 December) | Run ends as "partial". No sources invented |
| Real database | Opens correctly. One table added, nothing else changed |

**Fixed on 29 December**

- Source research took about 75 to 95 seconds per claim because a model ran in a slow number format. It now takes about 8 to 14 seconds.
- One lost connection no longer freezes the live progress view.
- "Files seen before" showed the wrong time and could list an investigation twice.

## 9. Demo

Follow [FINAL_DEMO_GUIDE.md](FINAL_DEMO_GUIDE.md).

## 10. Known limitations

- The audio check missed all 40 modern AI voices tested. Do not present it as a voice-clone detector.
- The video check looks at single frames and was not tested on face swaps.
- The image-claim match finds a different topic, not a wrong date or a similar place.
- The app is cautious: some true, well-known claims end as "Not enough evidence to decide".
- English only. No login, so it must stay on the local computer.

## 11. Human review still needed

- **50 claim labels:** none checked by a person.
- **120 candidate images:** all pending. An AI viewed the 41 flagged ones at full size; 17 are unresolved (7 licence, 10 date). They are not used in any result.

## 12. Submission checklist

- [x] Tests and build pass
- [x] Full workflow rehearsed in a browser
- [x] Database backed up twice
- [x] No keys, databases, uploads or model files among the files Git would add
- [x] Changes reviewed and approved by the project owner
- [x] Apache-2.0 `LICENSE` file added
- [ ] Run the demo examples once on the demo laptop
- [ ] Credit the seven models in the submission
