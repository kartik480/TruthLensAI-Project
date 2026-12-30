# M15: Media forensics

30 December 2026. For developers and reviewers of TruthLens AI.

**In short:** the app can now check signed Content Credentials, and it has a fair way to test its detectors. No detector
became more accurate. The voice check still misses modern AI voices, and there is still no deepfake or lip-sync detection.
Models, cut-offs, claim scoring and the fusion are unchanged.

## Existing capabilities

What the code does, not what the pages suggest.

| Check | What it really does | Level |
|---|---|---|
| AI-generated image | One model scores the whole picture | **Tested by this project** on 2,500 labelled images. No independent test |
| Edited areas in an image | Noise and compression maps that show where to look | Experimental. One artificial test |
| Synthetic voice | One model scores up to six 8-second sections | **Unreliable.** Small development check only |
| Sound measurements | Level, silence, frequencies | Description. Never used as evidence |
| Video frames | The image model on 12 frames | Prototype. No labelled videos tested |
| Faces in video | Boxes around faces | Shows where faces are. Identifies nobody |
| Scene changes, one-frame jumps, track timing | New. Simple measurements | Experimental. Never tested on labelled videos |
| Lip sync, same face over time | **Does not exist** | Shown as "Not available" |
| Content Credentials (C2PA) | New. Before, the app only noticed that they might be there | Cryptographic check of signer and file |
| EXIF, dates, GPS | Reads them | A lead. Anyone can edit them |
| Exact copies | Same SHA-256 in another investigation | Works. Near-copies are not found |

### Image: what the audit found

The saved scores of the earlier evaluation were broken down again. Nothing was tuned.

| Real photos wrongly flagged | Images | Rate |
|---|---|---|
| ImageNet | 444 | 1% |
| DOCCI | 197 | **11%** |
| Reddit | 230 | **11%** |

- **The published 3.9% false-alarm rate is an average of two very different sources.** The ImageNet pictures are mostly small. For ordinary large
  photos, expect about 1 in 9 to be flagged.
- **AI images found depend on the generator:** 99% for Illustrious (100 images), 80% for gpt-image-1.5 (65), 73% for z-image-turbo (187),
  71% for FLUX.2 klein (118) and 57% for Recraft v3 (only 14).
- **File type is mixed up with the label.** All real benchmark images are JPEG, but 161 AI images are PNG. PNG images were found more often
  (89% against 78%), so part of the result may come from the file type.
- **Small leak:** one calibration image also appears in the Reddit test set, and 11 Reddit test images have a near-copy in the same set. Too few to change the results.
- **The score is not a probability.** It was off by 3 points on benchmark images and by 16 to 25 on Reddit images.
- **App and evaluation agree.** On 47 images, raw outputs differed by at most 0.13.
- Recompression lowers the share of AI images found from 81% to 71% (benchmark) and from 66% to 53% (Reddit).

### Voice: why all 40 modern voices were missed

The same clips were scored again with changed preprocessing. AUC says how well scores separate AI from real voices: 0.5 is guessing, 1.0 is perfect.

| Change | Modern voices flagged | Real voices flagged | AUC, modern voices |
|---|---|---|---|
| None | 0 of 40 | 0 of 40 | 0.65 |
| Silence cut from the ends | 0 | **8** | 0.41 |
| Clip repeated to fill 8 seconds | 0 | 0 | 0.72 |
| First 4 seconds only | 0 | 1 | 0.59 |
| Limited to telephone quality | 0 | 0 | 0.70 |
| Noise added | 0 | 0 | 0.37 |

- **The model is the cause, not the preprocessing.** It hardly tells these voices from real ones, so a lower cut-off would flag real people as well.
- Its publisher reports results only on ASVspoof 2019, which predates modern voice generators. The training data is not documented.
- Sampling rate is not the cause: both groups are 16 kHz files, as the model expects. The labels are read correctly: the older computer voices still separate (AUC 0.99).
- There is no real voice detection. Sections below a loudness limit are skipped, so music and noise are scored as if they were speech.
- The check covers **one** modern generator, English, clean sound and short clips. Voice conversion, replay, other languages and noisy real recordings were never tested.

These clips had already been used to set the cut-off, so the table explains a failure. It is not a benchmark.

### Resources

RTX 3050 with 4 GB. The new checks use no model and no GPU memory. Reading credentials took under 10 ms for a small file. Scanning a 20-second
1080p test video took 1 second. The scan stops after 1,800 frames or 20 seconds of work.

## Implemented improvements

1. **Content Credentials** for JPEG, PNG, WebP, WAV, MP3, M4A, FLAC, MP4, MOV and AVI, with the official `c2pa-python` library.
   The tests use signed JPEG, PNG, WebP, WAV and MP4 files.

   | Shown as | Meaning |
   |---|---|
   | Signed by a recognised signer | Signature intact, file unchanged, signer on the C2PA trust list |
   | Signature does not match the file | Changed after signing. An ordinary edit can cause this |
   | None in this file | Normal. Says nothing about whether the file is genuine |
   | Not readable for this file type | WebM and OGG |
   | Cannot be verified | Unknown signer, credentials stored online, or damaged data |

   Signer, date, tool and editing history are shown, marked "unconfirmed" unless the signer is recognised. The report page has the status too.
2. **Experimental video checks** ([temporal.py](../backend/app/models/video/temporal.py)). A new one is one function and one line in a list.
3. **Evaluation framework** ([media_eval.py](../research/experiments/media_eval.py)), described below.
4. **Clearer result pages:** scores read "77 of 100" instead of a percentage called "calibrated". Detector name and version, raw score, cut-off,
   missing checks and an "experimental" or "prototype" label are shown.

Results saved earlier are not changed. They say that credentials were not checked.

## Evaluation architecture

```
manifest.csv  ->  check  ->  score (the app's own code)  ->  records.csv  ->  report.json
```

- **check** refuses to continue if a label, licence, source or reason for the label is missing, if a speaker or original appears in two splits, or if the same
  picture appears in two splits, also when resized or recompressed.
- **score** runs on validation or test files, never on training files. It saves label, prediction, raw score, cut-off, source, generator, size, preprocessing and outcome for each file.
- **report** gives the confusion matrix, precision, recall, F1, ROC AUC, false-positive and false-negative rates with 95% intervals, and calibration error for images.
  It does so for each media type, and by source, generator, condition, language and image size.
- **Precision depends on how common AI files are.** The report therefore gives it for the set, for half AI, and for a realistic share (5% by default).
  A cautious version uses the upper limit of the false-alarm rate.

Limits: near-copies that are cropped, mirrored or rotated are not found, and neither are near-copies of sound. The `group` column has to keep those apart.

A trial run on the 100 existing voice clips gave the earlier result again (0 of 40, 12 of 20, 0 of 40). It is a test of the tool, not a new result.

```powershell
backend\.venv\Scripts\python research\experiments\media_eval.py --help
```

### Near-copy search (design only)

1. Save the 64-bit picture hash from `media_eval.py` for each image.
2. Compare a new image with the saved ones. A plain scan is fast enough for many thousands of images.
3. Show matches as "looks like a picture in another investigation". Never as proof, and never in the verdict.

It needs a new database column, so an existing database must be migrated first. Finding copies on the web needs an outside service and sends the picture to it. That is a privacy decision.

## Dataset requirements

**Every file needs** a label with its reason (for example "made by us with generator X"), a source, a licence, the generator or edit method, and a group (speaker or original).
Opinions about whether something looks fake are not labels. Claim labels from M11 are not media labels.

| Purpose | Needed for a first useful test |
|---|---|
| Real photos | 500 or more, straight from many phones and cameras, plus copies sent through messaging apps |
| AI images | 50 or more for each current generator, in the same file types and sizes as the real photos |
| Edited photos | 200 or more pairs of original and edited, with the edited area marked |
| Real speech | 300 or more clips from 50 or more speakers, several languages, phone and noisy recordings |
| AI speech | 50 or more clips for each of at least 6 current generators, including voice cloning and voice conversion |
| Replayed speech | Real and AI clips played through a speaker and recorded again |
| Video | 100 or more real, 100 or more for each edit type (face swap, lip-sync), grouped by original video |

With 300 real files and no false alarm, the true rate can still be about 1%. Smaller sets say less.

### Suggested sources

Nothing was downloaded. "Stated" is what the publisher's page said on 30 December 2026. Read the full terms before use.

| Dataset | For | Licence stated |
|---|---|---|
| [DOCCI](https://huggingface.co/datasets/google/docci) | Real photos | CC BY 4.0. Part of it is already in the current test set |
| [OpenFake](https://huggingface.co/datasets/ComplexDataLab/OpenFake) | AI images | CC BY-NC 4.0. The image model's author trained on parts of it, so it is no independent test |
| [FLEURS](https://huggingface.co/datasets/google/fleurs) | Real speech, many languages | CC BY 4.0 |
| [LibriSpeech](https://huggingface.co/datasets/openslr/librispeech_asr) | Real English speech | CC BY 4.0 |
| [ASVspoof 5](https://zenodo.org/records/14498691) | AI and converted voices | ODC-By on Zenodo. **Check that it also covers the source recordings** |
| [MLAAD](https://huggingface.co/datasets/mueller91/MLAAD) | AI speech, many languages | CC BY-NC 4.0, access on request |
| [FaceForensics++](https://github.com/ondyari/FaceForensics) | Face-swap video | **Not verified.** Access by application only |

Check for each: commercial use, sharing of files and of scores, consent of the people shown or heard, and whether a detector was trained on it.

## Model limitations

- **Image:** trained elsewhere, partly on data like the test set. Only the centre is examined. Small edits are likely missed.
- **Voice:** do not use a result to say that a voice is genuine. The app never does.
- **Video:** 12 separate frames. Cut-offs come from still images. Face swaps were never tested.
- **Content Credentials:** they show who signed a file, not that its content is true. Revoked certificates are not looked up.
  The trust list is a copy from 30 December 2026 and [has to be updated by hand](../backend/app/services/c2pa_trust/README.md). No file with a currently
  recognised real-world signer was available for a test.

## Security considerations

- The credentials check never uses the network. A file can name an address for its credentials, so fetching would let an upload make the app contact any server. A test listens on such an address and confirms that nothing connects.
- The library reads untrusted files inside the server process, like the image and video decoders. The existing protection against files that crash the server covers it.
- Text from credentials is shortened and shown as plain text.
- New packages: `c2pa-python`, `cryptography`, `cffi`, `pycparser`, `toml`. The upload limits, website checks and rate limits of M18 are unchanged.

## Test results

| Check | Result |
|---|---|
| Backend tests | 290 passed, none skipped (37 new) |
| Frontend tests | 31 passed (3 new) |
| TypeScript check, production build | No errors |
| Evaluation framework self-test | Passed |
| Real app in Chrome with real models | Four files: signed by an unknown signer, tampered, video, voice. Shown correctly on wide and narrow screens, no page errors |

The new tests cover image shapes, four sample rates, short and long recordings, three frame rates, missing sound, missing metadata, unsupported, damaged and oversized files,
invalid credentials, a voice model that cannot load, and files left open. Tests replace the detection models with stand-ins, except where noted in the older image test.

**The first full run failed** with "not enough storage" errors. Four heavy jobs ran at once, and drive C: briefly ran out of the free space that the app requires,
probably because Windows enlarged its memory file. The same tests passed with two jobs at a time and temporary files on D:.

## Unvalidated features

Do not present these as detection: scene changes, one-frame jumps, track timing, noise and compression maps, the frame-based video result, and the voice result.
The three new video limits were chosen by hand.

## Remaining work

1. Collect labelled data as described above. Everything else depends on it.
2. Compare other voice models on that data, then replace the current one if one is clearly better. **Needs approval.**
3. Test the image model on new real phone photos. If 11% false alarms holds, choose a new cut-off on validation data. **Needs approval.**
4. Near-copy search, after a decision about the database change.
5. Lip sync and face consistency only with labelled video and a tested model.
6. Test with a file from a recognised signer, for example a current camera or phone that signs its photos.
