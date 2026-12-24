# Milestone 4 proposal: Cross-modal Evidence Fusion (CEF)

Status: PROPOSAL, 2026-12-24. Nothing here is implemented. CEF is a hypothesis, not a feature known to help.

## 1. Question and hypothesis

An authentic photo can carry a false claim, and an AI image can illustrate a true one. So image authenticity
and claim truth must stay separate outputs, and CEF must not average them into one "fake score".

- **H1:** using image, claim, evidence, source and context signals together judges an image-text post better than
  the best simpler baseline (section 5) on held-out data.
- **H2:** modelling uncertainty and conflict lowers confident errors at the same coverage.
- **Null result:** if CEF does not beat the baselines, ship the simple rules and report that.

## 2. Outputs

| Output | Values | Depends on |
|---|---|---|
| Image authenticity | existing detector verdict | image only, passed through unchanged |
| Claim outcome | existing five outcomes | text evidence only, passed through unchanged |
| Image-claim relation | consistent / out of context / unrelated / unknown | both; this is the new signal |
| Overall assessment | supported / misleading / contradicted / insufficient evidence | all of the above |

Each overall assessment lists the inputs that decided it. "Insufficient evidence" is a normal answer.

## 3. What exists and what is missing

| Input | Available now | Gap |
|---|---|---|
| Image authenticity | calibrated probability, verdict, metadata, integrity, forensic grids | Forensic signals did not separate AI from real images in our tests: show them, do not weight them. Calibration is poor on Reddit images (ECE 0.165). The score covers the whole image, so small edits are likely missed |
| Claims and evidence | `claim-report/1`: relation, NLI scores, relevance, excerpt, URL | NLI threshold (0.7) uncalibrated; `confidence` always null. English only; numbers are not compared exactly; Wikipedia alone can only give "inconclusive"; Tavily and Google Fact Check not yet tested live |
| Source reliability | tier, primary/strong flags, independence group, date | Hand-made tier list |
| Context and provenance | EXIF, edit-software and generator-prompt notes, hashes, whether C2PA Content Credentials appear present | C2PA contents and signature are not read or verified; no search for earlier appearances of an image |
| Image-claim link | shared `investigation_id` only | **Nothing states what the image shows.** Without this there is no cross-modal reasoning |

The last row is the first thing to build. Candidates: OCR for text in images, and a small image-text similarity
model (CLIP or SigLIP). The detector's own peak was about 105 MB of the 4 GB GPU, so a small encoder should fit,
but that needs measuring. Similarity shows topical match, not that a caption's date or place is right.

## 4. Approaches

| Approach | For | Against | Use |
|---|---|---|---|
| Decision-level fusion (rules, or logistic regression on module outputs) | Explainable, few parameters, tolerates a missing modality | Cannot see fine image-text detail | **Build first** |
| Evidence graph (claims, passages, sources, images as typed nodes and edges) | Matches the stored data; keeps citations and independence groups | A learned graph network needs far more labels than we have | **Representation only**, with deterministic rules over it |
| Uncertainty-aware reasoning (calibration, abstention, conflict handling) | Directly targets confident errors | Dempster-Shafer combination is reported to be sensitive to conflicting evidence | **Build second**, on top of decision-level fusion |
| Feature-level fusion (concatenate embeddings, small MLP) | Cheap to train on frozen embeddings | Weak explanations; may learn dataset shortcuts | Experiment only |
| Cross-attention over image regions and passages | Most expressive | Needs thousands of labelled pairs; attention is not an explanation | Experiment only, if feature-level fusion beats decision-level |

Proposed CEF v1: evidence graph as the data structure, decision-level rules, then calibrated abstention.
Smaller option: decision-level rules on a flat record, without the graph. Start there if the graph adds nothing
the flat record cannot express.

## 5. Baselines and ablations

Every system gets the same retrieved evidence, saved once, so retrieval noise does not decide the comparison.

1. Majority class.
2. Image only (detector verdict).
3. Text only (milestone 3 outcome).
4. Image-text similarity threshold only.
5. Simple rule: text outcome, plus a separate warning when the image is likely AI.
6. Logistic regression on all module outputs.
7. CEF v1, then CEF minus each input: authenticity, support, contradiction, source tiers, context, uncertainty.

Baselines 4 and 5 matter most. Published work has questioned whether out-of-context detection gains reflect
factual reasoning or mainly image-text similarity.

## 6. Data

| Set | Use | Caution |
|---|---|---|
| `research/claim_eval.csv` (50 rows) | Milestone 3 regression check | All labels unchecked; text only; too small to train or calibrate on |
| AVerImaTeC (1,297 real image-text claims with web evidence) | Main test set | Reported as CC-BY-NC-4.0: research use only. Confirm terms before download |
| NewsCLIPpings (synthetic out-of-context pairs) | Image-claim relation | Synthetic mismatches; check access and licence |
| OpenFakeTiny (already local) | Authenticity regression | No claims |

Split by event or source, not at random. Tune only on the development split and use the test split once.

## 7. Metrics and decision rule

- Macro-F1, and **false-supported** and **false-contradicted** rates (same definitions as milestone 3).
- Calibration (Brier score, ECE) and risk at fixed coverage.
- Robustness: missing image, missing evidence, conflicting evidence, recompressed image.
- Paired bootstrap 95% intervals over claims.

Fix this rule before the test run: adopt CEF only if its macro-F1 gain over the best baseline has an interval above
zero **and** false-supported does not rise. Otherwise ship baseline 5.

## 8. Order of work

0. **Gate:** human-check the 50 labels, configure keys, run the milestone 3 evaluation. Fusing an unmeasured claim engine
   would hide its errors.
1. Add Alembic only if an existing table must change; a new `fusion_assessments` table does not need it.
2. Freeze a versioned `fusion-input/1` record joining image findings and `claim-report/1`.
3. Build the image-claim link and measure it alone.
4. Offline harness with cached evidence, baselines 1 to 6.
5. CEF v1 and ablations. Apply the decision rule.
6. Only then the API, worker and page.

## 9. Risks

- Few labels: small differences will not be detectable, and the report must say so.
- Leakage: retrieved pages may include the fact-check that supplied the label. Exclude them, or report both ways.
- Detector false positives (11% of real Reddit images in our tests) must never lower a claim's outcome.
- Tavily's free tier (1,000 searches a month, 2 per claim) covers about 500 claims, so evidence must be cached.

## 10. Decisions needed

1. Is a non-commercial dataset licence acceptable?
2. Is the overall assessment wanted as one label, or only the separate findings side by side?
3. May uploaded images be sent to a reverse-image-search service? It is the strongest context signal, but a privacy cost.

## Sources

From search summaries and abstracts; read the full papers before relying on their numbers.

- [Open-domain fact-checking of out-of-context images (CVPR 2022)](https://openaccess.thecvf.com/content/CVPR2022/papers/Abdelnabi_Open-Domain_Content-Based_Multi-Modal_Fact-Checking_of_Out-of-Context_Images_via_Online_Resources_CVPR_2022_paper.pdf)
- [Similarity over Factuality](https://arxiv.org/abs/2407.13488)
- [RED-DOT: relevant evidence detection](https://arxiv.org/abs/2311.09939)
- [AVerImaTeC](https://arxiv.org/abs/2505.17978) and its [shared-task report](https://arxiv.org/abs/2602.11221)
- [Trusted Multi-View Classification](https://arxiv.org/abs/2102.02051) and a [critique of Dempster-Shafer under conflict](https://arxiv.org/abs/2409.00755)
