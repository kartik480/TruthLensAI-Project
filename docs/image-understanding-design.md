# Image understanding for CEF: technical design

Status: DESIGN, 2026-12-24. Not implemented. The two models were downloaded and measured with a throwaway script;
the application does not load them.

## Problem

The milestone 2 detector (ViT-S/16, one output) estimates whether an image is AI-generated. It says nothing about what
the image shows, so a claim cannot be compared with it. This design adds that, next to the detector and never feeding it.

## Recommendation

| Job | Model | Licence | Parameters | Download |
|---|---|---|---|---|
| Caption, objects, OCR | `florence-community/Florence-2-base` @ `00921df6` | MIT | 0.23B | 463 MB |
| Image-to-claim similarity | `google/siglip2-base-patch16-224` @ `75de2d55` | Apache-2.0 | 0.38B | 1.5 GB |
| Entities in the caption and OCR text | spaCy `en_core_web_sm`, already installed | MIT | | 0 |

Both run in the installed `transformers` 5.27.1 without custom code, so there is no new dependency. Do not use
`microsoft/Florence-2-base`: it is the same model but needs `trust_remote_code=True`.

Rejected (sizes from the Hugging Face API):

| Model | Why not |
|---|---|
| SmolVLM-500M (1.0 GB), BLIP base (1.0 GB) | Would fit; no detection boxes. SmolVLM is the fallback if Florence captions prove too weak |
| Moondream2 (3.9 GB) | Weights alone nearly fill 4 GB; needs custom code |
| Qwen3-VL-2B (4.3 GB) | Exceeds 4 GB before any image is loaded, unless quantized |

Smaller option: SigLIP 2 alone. It gives the image-claim signal for one model; captions then wait until needed.

## Measured on this laptop (RTX 3050, 4095 MB, 3305 MB free, float16)

| Step | Result |
|---|---|
| Detector alone, peak | 105 MB |
| Detector + SigLIP 2, peak | 830 MB |
| Detector + SigLIP 2 + Florence-2, peak | **1449 MB** (1478 MB reserved) |
| SigLIP 2, one image and one text | 87 ms, including preprocessing |
| Florence-2 caption / objects / OCR | 1.0 to 1.8 s / 0.4 to 0.9 s / 0.2 to 0.3 s; first call 6.8 s, worst OCR 5.5 s |

All three fit together, so no model swapping is needed. System RAM (often under 3 GB free) is the tighter limit.

## What the smoke test showed

These are a handful of local images, not an accuracy measurement.

- **Topic matching works.** For 60 AI images with known prompts, the right prompt ranked first of 60 for 42.
  Mean similarity was 0.133 for the right prompt and 0.012 for others.
- **Place and date are invisible to it.** One bird photo scored 0.177 for "a black grouse in Scotland in 2019", 0.191 for
  "... in Canada in 2024" and 0.180 with no place. "A red fox" scored 0.029. Similarity can say "unrelated"; it can
  never say "correctly captioned".
- **Captions miss things.** One described two small figures and a castle, but not the giant face that dominates the picture.
- **OCR invents text.** Images without text returned "O", "-" or "X", and stylized lettering returned meaningless characters.

## Design

### 1. Caption
Florence `<DETAILED_CAPTION>`, stored as "model description", never as fact and never as evidence for a claim.

### 2. Entities and objects
`<OD>` gives labels with boxes. Counts are unreliable: one skyline gave eight overlapping "skyscraper" boxes. spaCy extracts
names from the caption and OCR text. Do not identify people from faces; a name may come only from visible text.

### 3. Image-to-claim matching
Cosine similarity of the image with each verifiable claim, up to 64 text tokens. Three results: `related`, `unrelated`, `unclear`.
Both cut-offs must be fitted on labelled pairs; none are proposed here. `related` means same topic only.
Do not run the NLI model on caption against claim to decide truth: a caption error would become false evidence.

### 4. Image context
- Reuse milestone 2 metadata: dates, editing software, GPS presence, C2PA presence.
- Compare the EXIF date with a date in the claim. A mismatch is a question for the reader, not a verdict: camera clocks are wrong and EXIF is editable.
- OCR text can be shown and offered as a new claim for the user to confirm, never researched automatically. Drop results under 3 letters.
- Earlier appearances of an image need reverse image search, an external service that receives the upload. Not included; needs a decision.

### Where it goes

- `backend/app/models/image/understanding.py`, same lazy-load, lock and CPU fallback pattern as `detector.py`.
- Runs on the existing single image worker after the detector, so GPU work stays serial. If it fails, the detector result is still stored.
- New table `image_understanding` (evidence id, caption, objects, OCR, entities, model revisions, error) and
  `image_claim_links` (evidence id, claim id, similarity, relation). New tables only, so no migration tool is needed.
- Output record `image-context/1`, joined to `claim-report/1` on `investigation_id`.

## Before trusting it

1. Label about 100 image-claim pairs (related, unrelated, right topic but wrong place or date) and fit cut-offs on half.
2. Report precision for `unrelated`, the only result CEF should act on at first.
3. Check captions on 50 images for wrong or missing main subjects.

## Sources

- [Florence-2 base model card](https://huggingface.co/microsoft/Florence-2-base), [native port](https://huggingface.co/florence-community/Florence-2-base)
- [SigLIP 2 base model card](https://huggingface.co/google/siglip2-base-patch16-224), [paper](https://arxiv.org/abs/2502.14786)
- [SmolVLM paper](https://arxiv.org/abs/2504.05299)
