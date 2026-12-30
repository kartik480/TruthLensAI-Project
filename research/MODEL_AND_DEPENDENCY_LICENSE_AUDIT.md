# Model and dependency licence audit

29 December 2026. For the project team and hackathon judges. This is a record of published licence statements, not legal advice.

**Method:** licences were read from the official model pages at the exact revisions the app uses, where a revision is pinned, and from the metadata of the installed packages.
VERIFIED means the publisher's own page or file states the licence. It does not mean that the publisher had the right to grant it.

## Summary

- **All seven models have a published MIT or Apache-2.0 licence.** That includes the four that were still open yesterday.
- **Some training data has non-commercial terms.** Whether that limits commercial use of a model is legally unsettled. It matters little for a hackathon demo, but check it before selling a product.
- **The repository contains no model weights.** They are downloaded from the publishers, so the project does not redistribute them.
- **The project's own code is licensed under [Apache-2.0](../LICENSE).** This does not change the licence of any model, dataset or library listed here.
- **Before shipping an installer or container, check the `av` package:** it contains the x264 and x265 video libraries.

## Models used by the app

| Model | Source | Licence | Status |
|---|---|---|---|
| Community Forensics, 2026 fine-tune | [Thermostatic/community-forensics-frontier-detector-2026-08](https://huggingface.co/Thermostatic/community-forensics-frontier-detector-2026-08) | MIT | VERIFIED |
| SigLIP 2 base | [google/siglip2-base-patch16-224](https://huggingface.co/google/siglip2-base-patch16-224) | Apache-2.0 | VERIFIED |
| wav2vec 2.0 voice check | [Gustking/wav2vec2-large-xlsr-deepfake-audio-classification](https://huggingface.co/Gustking/wav2vec2-large-xlsr-deepfake-audio-classification) | Apache-2.0 | VERIFIED |
| YuNet face finder | [opencv/face_detection_yunet](https://huggingface.co/opencv/face_detection_yunet) | MIT, © 2020 Shiqi Yu | VERIFIED (licence file read) |
| DeBERTa v3 stance model | [MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli](https://huggingface.co/MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli) | MIT | VERIFIED |
| MiniLM sentence model | [sentence-transformers/all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) | Apache-2.0 | VERIFIED |
| spaCy `en_core_web_sm` 3.8.0 | [spacy/en_core_web_sm](https://huggingface.co/spacy/en_core_web_sm) | MIT, © 2021 ExplosionAI | VERIFIED (licence file in the package) |

### Duties

| Licence | Commercial use | Attribution | If you redistribute the model |
|---|---|---|---|
| MIT | Allowed by the licence | Keep the copyright and licence text | Include that text |
| Apache-2.0 | Allowed by the licence | Keep notices | Include the licence and any NOTICE file, and state your changes |

The authors of the DeBERTa stance model ask to be cited (Laurer et al., 2022). Link: https://osf.io/74b8k.

### Base models and training data

| Model | Base model and its licence | Training data to know about |
|---|---|---|
| Community Forensics fine-tune | OwensLab/commfor-model-384, MIT | The base model's data includes CommunityForensics (CC BY 4.0) and CommunityForensics-Small (CC BY-NC-SA 4.0). The fine-tune's page says that data terms "remain those of their respective sources" |
| SigLIP 2 | None stated | WebLI, an internal Google dataset. Terms: UNVERIFIED |
| Voice check | alefiury/wav2vec2-large-xlsr-53-gender-recognition-librispeech, Apache-2.0 | The page does not name the training data. UNVERIFIED |
| YuNet | None stated | Not stated. UNVERIFIED |
| DeBERTa stance model | microsoft/deberta-v3-base, MIT | MultiNLI, FEVER and **ANLI (CC BY-NC 4.0)** |
| MiniLM | nreimers/MiniLM-L6-H384-uncased, MIT | More than 20 sets, including MS MARCO. Its Hugging Face page states no licence. UNVERIFIED |
| spaCy model | None | OntoNotes 5 (commercial licence held by Explosion), WordNet 3.0 |

## Used only for tests

| Item | Use | Licence | Status |
|---|---|---|---|
| facebook/mms-tts-eng | Made 40 test voices | **CC BY-NC 4.0** | VERIFIED. Not shipped |
| OpenFakeTiny | Test images | No licence on its own page. The parent set OpenFake is CC BY-NC 4.0 | UNVERIFIED for the small set. Not shipped |
| LibriSpeech sample | 40 real voices | The full set is CC BY 4.0; the sample's page states none | UNVERIFIED for the sample. Not shipped |

The image-claim cut-offs and the image detector's score calibration are numbers derived from OpenFakeTiny. The repository contains those numbers and per-image scores, but not the images.

## Python packages

111 installed packages were listed from their own metadata. Nearly all are MIT, BSD, Apache-2.0, ISC or PSF.

| Package | Licence | What to know |
|---|---|---|
| `av` 18.1.1 | BSD-3-Clause for the wrapper | It includes FFmpeg 8.1.3, which reports "LGPL version 3 or later", **and the x264 and x265 libraries, which their makers publish under the GPL or a commercial licence.** The terms of the combined package are UNVERIFIED. Installing it with pip is normal use; shipping it to others needs a check |
| `opencv-python-headless` 5.1.0.95 | Apache-2.0 | Includes FFmpeg under the LGPL. If you ship it, include its third-party notices |
| `certifi`, `tqdm`, `meteorjson` | MPL-2.0, alone or with others | Only changed files of these packages must be shared. None was changed |
| `torch` 2.11.0+cu128 | BSD-3-Clause | The CUDA build includes NVIDIA libraries with their own terms, which were not reviewed. UNVERIFIED |
| `setuptools` 79.0.1 | Not stated in its metadata | UNVERIFIED here. A build tool, not part of the app |
| `c2pa-python` 0.39.2, with `cryptography`, `cffi`, `pycparser` and `toml` | MIT or Apache-2.0 for `c2pa-python` | Added on 30 December 2026, after the count above. It contains a compiled Rust library, whose own parts were not reviewed |
| `langgraph`, `fastapi`, `SQLAlchemy`, `spacy` | MIT | No concern found |
| `transformers`, `timm`, `sentence-transformers` | Apache-2.0 | No concern found |

## JavaScript packages

Read from `package-lock.json`. Nearly all are MIT, ISC, BSD or Apache-2.0. React, Vite, Tailwind, Recharts and axios raise no concern.
`lightningcss` is MPL-2.0 and only builds the styles. No GPL package was found.

## Online services

| Service | Note |
|---|---|
| Wikipedia | Text is CC BY-SA. Reports show short excerpts with a link to the page |
| Tavily, Google Fact Check | Terms read on 29 December 2026. Open questions remain: [search service terms](../docs/ATTRIBUTION.md#search-service-terms) |
| Source excerpts | They belong to their publishers. Reports show short passages with links |

## Model credits

Checked on 29 December 2026 on each publisher's page. The papers name the authors of the original method or base model.

| Model | Use in TruthLens AI | Made by | Licence |
|---|---|---|---|
| [Community Forensics frontier detector](https://huggingface.co/Thermostatic/community-forensics-frontier-detector-2026-08) | AI-image check, video frames | Thermostatic. Independent fine-tune of [OwensLab's model](https://huggingface.co/OwensLab/commfor-model-384) by Jeongsoo Park and Andrew Owens ([paper](https://arxiv.org/abs/2411.04125)) | MIT |
| [SigLIP 2 base](https://huggingface.co/google/siglip2-base-patch16-224) | Does the image match the claim | Google. Michael Tschannen, Alexey Gritsenko, Xiao Wang and others | Apache-2.0 |
| [wav2vec2 deepfake audio classification](https://huggingface.co/Gustking/wav2vec2-large-xlsr-deepfake-audio-classification) | Synthetic-voice check | Gustking, from a model by [alefiury](https://huggingface.co/alefiury/wav2vec2-large-xlsr-53-gender-recognition-librispeech), from Meta's [XLS-R](https://huggingface.co/facebook/wav2vec2-xls-r-300m) by Arun Babu and others ([paper](https://arxiv.org/abs/2111.09296)) | Apache-2.0 |
| [YuNet](https://huggingface.co/opencv/face_detection_yunet) | Finds faces in video frames. Identifies nobody | Wei Wu, Hanyang Peng and Shiqi Yu, published by OpenCV | MIT, © 2020 Shiqi Yu |
| [all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) | Finds passages relevant to a claim | Sentence Transformers, based on Microsoft's MiniLM by Wenhui Wang and others ([paper](https://arxiv.org/abs/2002.10957)) | Apache-2.0 |
| [DeBERTa-v3-base-mnli-fever-anli](https://huggingface.co/MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli) | Does a passage support or contradict a claim | Moritz Laurer, based on Microsoft's DeBERTaV3 by Pengcheng He and others ([paper](https://arxiv.org/abs/2111.09543)). The author asks to be cited: Laurer, van Atteveldt, Casas and Welbers, "Less Annotating, More Classifying", 2022 | MIT |
| [spaCy en_core_web_sm](https://huggingface.co/spacy/en_core_web_sm) | Splits text and finds names | Explosion | MIT, © 2021 ExplosionAI |

**What the licences ask for:** if you give someone a copy of a model, include its licence text and copyright notice, and for Apache-2.0 also say what you changed. The repository contains no model files, so this does not apply to it today. Crediting the authors in the submission is still good practice.

## To do

1. Done on 29 December: the project code is licensed under Apache-2.0.
2. Credit the seven models in the submission. Use the model credits above.
3. Before commercial use, get advice on the non-commercial training data.
4. Before shipping a packaged app, settle the `av` question.
