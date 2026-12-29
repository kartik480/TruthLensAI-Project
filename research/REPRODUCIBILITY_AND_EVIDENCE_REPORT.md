# Reproducibility and evidence report

29 December 2026. Which reported figures can be repeated from what is saved, and which cannot.

| Label | Meaning |
|---|---|
| VERIFIED | Checked directly against code, test output or reliable documents |
| MEASURED | Backed by a documented experiment |
| PROVISIONAL | A result exists but needs more validation |
| UNVERIFIED | Not enough evidence |
| NOT IMPLEMENTED | Does not exist |

## Results

| Figure | Evidence | Repeated on 29 December? | Status |
|---|---|---|---|
| Image detector: 65.5% of AI and 10.9% of real Reddit images flagged | Saved score for every image and script | **Yes, identical**, from the saved scores. The images were not scored again | MEASURED |
| Claims: 43 of 50 correct | Saved results, labels and script | **Count recalculated.** The live research was not repeated | PROVISIONAL |
| Image-claim match on 91 photos: 100% and 94.6% | Script and images | **Yes, identical**, full rerun | MEASURED, as a development check |
| Video: 0 of 12 and 8 of 12 frames | New saved script and same images | **Yes, same counts**, full rerun | MEASURED, as a development check |
| Audio: 0 of 40, 12 of 20 and 0 of 40 | New saved script and the original clips | **Yes, same counts**, full rerun | MEASURED, as a development check |
| Rejected face model: AUC 0.575 against 0.982 | Figures only | No. The script is not in the project | UNVERIFIED |
| Rejected audio model: 0 of 40 caught | Figures only | No. The script is not in the project | UNVERIFIED |
| Accuracy of evidence fusion | None | Never measured | UNVERIFIED |
| Accuracy on real face swaps or lip-sync videos | None | Never measured | UNVERIFIED |

## Conditions

Laptop with an RTX 3050 (4 GB), Windows 11, Python 3.11, PyTorch 2.11.0. Model revisions are fixed in the code.

### Claims (PROVISIONAL)

- **Sample:** 50 claims, mostly famous facts. All 50 have `human_checked = no`; the expected labels were checked by an AI only.
- **Check:** the label file has the same content fingerprint as the one recorded in the results. The 43 correct answers were counted again.
- **Cannot be repeated exactly:** web search results change over time.
- **Speed fix on 29 December:** the stance model now runs in 32-bit instead of 16-bit. All 923 saved passages were scored again in 32-bit, on the GPU. The largest score change was 0.0058, and no passage crossed the decision cut-off. The saved results were not changed.
- **The figure stays provisional until a person has checked all 50 labels.**

### Image-claim match

- **Sample:** 183 real photos with captions from OpenFakeTiny. 92 were used to set the cut-offs and 91 to check them.
- **Limits:** the captions were not checked by a person. The wrong captions describe very different scenes, so the test is easy.
- **Script:** `experiments/fit_match_cutoffs.py`

### Video

- **Sample:** two clips, one from 36 real and one from 36 AI images of the OpenFakeTiny core test. Each image is shown for a quarter of a second. The app samples 12 frames per clip.
- **Limits:** these are slideshows. Two clips cannot give an accuracy figure.
- **Also tried once:** one filmed clip of a waterfall. No frame was flagged, and 10 of 12 scored clearly low.
- **Script and results:** `experiments/eval_media_prototypes.py`, `results/media_prototype_check.json`

### Audio

- **Sample:** 40 LibriSpeech clips, 40 clips of the same sentences from Meta's MMS voice, and 20 from the Windows voice.
- **Limits:** the 0.85 cut-off was set on these same clips, so this is not an independent test. Only two synthetic voices were used. The newest commercial voices and voice clones were not tested.
- **Clips:** kept in `datasets/audio-check/`, which is not in Git. The results file holds a checksum for each group. The MMS voice adds randomness, so newly made clips would differ slightly.
- **Script and results:** the same as for video

## How to repeat

From `research/experiments`:

```powershell
$py = "..\..\backend\.venv\Scripts\python"
& $py eval_media_prototypes.py --out ..\results\my_check.json   # about 2 minutes; never overwrites a file
```

`fit_match_cutoffs.py` and `summarize_image_scores.py frontier` repeat the image figures, but **they write over their result files**. Commit or copy those files first.

Someone who only has the Git repository can recalculate the claim count and the image-detector figures. The other checks also need the images or clips.
