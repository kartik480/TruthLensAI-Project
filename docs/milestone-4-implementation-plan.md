# Milestone 4 implementation plan: image understanding

Status: PLAN, 2026-12-28. Nothing here is implemented or measured unless it says "measured".
It turns the [proposal](milestone-4-proposal.md) and the [design](image-understanding-design.md) into ordered work.

## Scope

This plan covers the image-claim link, the missing input for Cross-modal Evidence Fusion (CEF). It does not cover fusion itself.

**Gate:** do not start phase 3 until the 50 claim labels are approved and the milestone 3 evaluation has run.
Phases 1 and 2 are research only and can start before that.

| Phase | Delivers | Changes the app? |
|---|---|---|
| 1. Evaluation dataset | Labelled image-claim pairs | No |
| 2. Baseline measurement | Cut-offs and measured error rates, or a decision to stop | No |
| 3. SigLIP 2 in the backend | A stored image embedding per upload | Yes |
| 4. Image-to-claim matching | `related` / `unrelated` / `unclear` per claim | Yes |
| 5. Content and context comparison | Date, place and visible-text checks shown to the reader | Yes |

Measuring comes before building because the matching result is useless without cut-offs, and nobody knows yet whether they will be good enough.

## What is already in place

- Weights for `google/siglip2-base-patch16-224` and `florence-community/Florence-2-base` are in `storage/models/huggingface`. No download is needed.
- `transformers` 5.27.1 loads SigLIP 2 without a new dependency. This checkpoint declares `model_type: siglip`, so load it
  with `AutoModel`; `Siglip2Model` is for the variable-resolution checkpoints.
- Measured on 24 December: detector, SigLIP 2 and Florence-2 together peaked at 1449 MB of the 4096 MB GPU memory.
- System memory is the tighter limit: 1.5 to 3.0 GB of 16 GB was free on 28 December.

## Phases 1 and 2: dataset and baseline measurement

Specified in [milestone-4-readiness.md](milestone-4-readiness.md): 120 images, 360 pairs in four kinds, two independent reviewers, and a comparison of
SigLIP 2, caption matching and rules. The local images turned out to have too few known places and dates, so the photos need another source.

**Decision rule, fixed:** build phases 3 and 4 only if precision for `unrelated` on the test images is at least 90%, its recall
is at least 50%, and SigLIP 2 beats the caption baseline on AUC. If a simpler system does as well, use it. If nothing passes, show no relation and record the null result.

**Outside datasets**

| Set | Status on 28 December | Use |
|---|---|---|
| DOCCI | CC BY 4.0 on Hugging Face | Safe source of real photos with human descriptions |
| OpenFakeTiny | The copy lists no licence; its parent is CC BY-NC 4.0 | Local evaluation only |
| AVerImaTeC | The Hugging Face copy lists no licence. The proposal's "CC-BY-NC-4.0" is **not confirmed** | Do not download until the authors' terms are found |
| NewsCLIPpings | Listed as Apache-2.0, but its images come from VisualNews, whose terms were not found | Later, if access is clear |

## Phase 3: SigLIP 2 in the backend

- New `backend/app/models/image/understanding.py`, following `detector.py`: load on first use, a lock, CPU fallback, pinned revision `75de2d55`, a `CARD` with limitations.
- `embed_image(image)` and `embed_text(texts)` return normalised vectors. Pad text to the 64 tokens the model expects and record when a claim was cut. Confirm lower-casing and padding against the model card first.
- New table `image_understanding`: evidence id, embedding, model revision, error. A new table needs no migration tool.
- Run it in `analysis.run` after the detector result is committed, on the same single worker.

**Must not break:**
- A failure here must not mark the investigation `failed`, and must leave the detector result untouched.
- `run` skips images that already have an analysis, so earlier uploads get no embedding. Show "not available" for them; do not reprocess silently.

## Phase 4: image-to-claim semantic matching

- New table `image_claim_links`: evidence id, claim id, similarity, relation, cut-off version.
- Images and claims finish at different times. Use one `link(investigation_id)` that is safe to repeat, queued on the image worker when either side finishes.
- Match verifiable claims only.
- Output `image-context/1`, joined to `claim-report/1` by `investigation_id`.
- Wording: "This picture appears to be about something else" or "Same topic. This does not show the caption is accurate."

**Rule for tests:** the relation never changes the detector's verdict or the claim's outcome.

## Phase 5: content and context comparison

Each check reports `agrees`, `differs` or `not available`, with both values shown. No check gives a verdict.

| Check | From the image | From the claim | Caution |
|---|---|---|---|
| Date | EXIF capture date | Dates found by spaCy | Camera clocks are wrong and EXIF can be edited |
| Place | GPS presence only | Place names | Comparing needs a place lookup, so it stays `not available` at first |
| Visible text | Florence-2 OCR, 3 letters or more | Names and numbers | OCR invented text in the smoke test |
| Content | Florence-2 caption, shown as "model description" | Shown side by side | Never used as evidence |

Build the date check first: it needs no model. Add Florence-2 only if phase 2 shows captions or OCR help.

The proposal's `out of context` value stays unused in this version. Finding it reliably needs a reverse image search, which sends the upload to an outside service.

## Tests

- Fake encoder: relation at, above and below each cut-off; over-long claims; claims first, images first; repeated linking.
- Encoder failure: the detector result and investigation status are unchanged.
- One real-model test, skipped when weights are absent, as for the detector.
- All existing backend and frontend tests still pass.

## Risks

| Risk | Response |
|---|---|
| "Related" read as "true" | Fixed wording, `wrong_context` results published |
| Web photos may have been in SigLIP 2's training data | State it as a limit; it cannot be ruled out |
| Labels reflect one person's view | Two people label separately; report agreement |
| Low system memory | Measure it in phase 2, before the backend loads another model |
| English only | State it on the page |

## Decisions

Made on 28 December 2026 and recorded in section 4 of [milestone-4-readiness.md](milestone-4-readiness.md).
Still open: who the second reviewer is, and approval to download the photos.
