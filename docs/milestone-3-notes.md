# Milestone 3 development notes: Claim Intelligence Engine

Built 2026-12-23. Design and data flow: [architecture.md](architecture.md). Endpoints: [api.md](api.md).

## Decisions, and where they differ from milestone-3-plan.md

| Plan | Built | Why |
|---|---|---|
| LLM extracts claims (Gemini, Ollama or paid) | spaCy sentences plus transparent rules, no LLM | No key, no cost, nothing paraphrased: every claim is an exact span of the input. Decision 1 of the plan no longer needs an answer |
| Safe fetcher for arbitrary pages plus trafilatura | No page fetching. Passages are the excerpts Tavily returns and Wikipedia article text from its API | Removes the SSRF surface and a dependency. Cost: Tavily excerpts are short |
| BM25 ranking | Word-overlap pre-filter (8 per source), then MiniLM embeddings | Embedding every passage of a long article took 36 s on the test machine |
| Fact checks never decide | A ClaimReview counts only if the reviewed claim matches this one and the rating is plainly true or false: a "false" review needs this claim to entail the reviewed one, a "true" review the reverse. Otherwise it is context | A matching "False" rating from a fact-checker is direct evidence. Partial ratings ("Misleading", "Half true") stay context |
| Separate `fact_checks` table | Fact checks are sources with `source_type: fact_check` and a `rating` on the evidence | One evidence model for milestone 4 |
| Review step before research | `POST /research` takes optional `claim_ids`; the page researches all verifiable claims at once | The user asked for one Submit and investigate action. The API still allows choosing |
| Milestone 3 also covered video | Text claims only. The roadmap now has CEF as milestone 4, video and audio as 5 | The user's milestone 4 is CEF |

## Rules (version claim-rules-3)

Qualifying sources: official, peer-reviewed, fact-checker, established news (all "strong") and reference.
Unknown, user-generated and preprint sources are shown but never counted.

| Outcome | Rule |
|---|---|
| Supported | 1 primary source (official or peer-reviewed), or 2 independent qualifying groups including a strong one, support; no comparable contradiction |
| Contradicted | The same, reversed |
| Mixed | One side meets the bar and the other has strong or sufficient evidence |
| Inconclusive | Everything else. The explanation says whether nothing was found, the evidence was too weak or single-sourced, or providers failed |
| Not verifiable | Opinion, prediction or unclear. Never researched |

Independence: same publisher (BBC's two domains count as one), same headline, same wire agency (a "(Reuters)", "(AP)" or
"(AFP)" dateline), or passages with embedding cosine 0.9 or more (one report repeated) form one group.

## Verification done

- Backend: `pytest`: 62 passed, 1 skipped (the real image detector test; its weights are not downloaded on this machine).
  The original 32 tests alone: 31 passed, 1 skipped, the same as before milestone 3.
- Frontend: `npm test`: 3 passed. `npm run build`: passed (the 766 kB bundle warning predates this milestone).
- Real models: `test_real_text_models` ran against the downloaded NLI and MiniLM weights and passed.
- Live run against real Wikipedia, no API keys, 3 verifiable claims:
  - "The Eiffel Tower was completed in 1889 in Paris.": one Wikipedia passage entails it (0.92), so inconclusive, because one publisher is one independent source.
  - "Mount Everest is the tallest mountain in Africa.": three Wikipedia passages contradict it (0.95 to 0.996), still inconclusive for the same reason.
  - "The Great Wall of China is visible from the Moon...": context only, inconclusive.
  - Run `completed`, providers reported as `wikipedia: ok, web: not_configured, fact_check: not_configured`.
- A first live run failed with Wikipedia HTTP 403. The run was correctly marked `failed` and nothing was concluded.
  Cause: Wikimedia refuses the httpx client (urllib and curl with the same User-Agent get 200), so the Wikipedia
  provider uses the standard library.
- Not run live: Tavily and Google Fact Check (no keys). Their parsing is covered only by fakes shaped like their documented responses.

## Performance measured on this machine

This machine reported 3.5 GB physical RAM (about 0.6 GB free), no CUDA and no `nvidia-smi`, not the 16 GB and
NVIDIA GPU in the plan. With the page file on D: doing most of the work:

- Wikipedia lookup: about 4 s per claim.
- First model load: MiniLM about 20 to 40 s, DeBERTa about 20 s. Once a "paging file is too small" error occurred
  while the server already held the models.
- NLI: 25 to 56 s for 6 short pairs on 2 torch threads. A full single-claim research run took 142 s warm.

On a machine with free RAM, expect seconds rather than minutes. This has not been measured.

## Refinement (after the first commit)

- Syndicated copies: the same headline on different sites now joins one independence group, even when the text was edited.
- `retrieved_at` is exposed per source and refreshed whenever the source is fetched again.
- `indicators.evidence_strength` and `strength_reason` separate evidence strength from model scores and overall uncertainty.
  Assessments stored before this change have no strength; the page says "Not recorded".
- `POST /claim-runs/{id}/retry` and a "Retry incomplete research" button.
- Claim page: evidence quality breakdown and a numbered source reference list.
- No schema change: the new values live in existing JSON columns (`indicators`, `config`) or existing columns (`retrieved_at`).

## Validation fixes (milestone 3.5, rules version claim-rules-3)

- Fact checks could reverse a verdict: similar wording (relevance 0.8) was enough to apply a rating, so "Sydney is the
  capital" rated False counted against "Canberra is the capital". Entailment in the right direction is now required.
- "Partly false", "Not false" and "True but misleading" are context, not a verdict.
- bbc.com and bbc.co.uk, and stories carrying the same agency dateline, no longer count as independent.
- A dropped connection or malformed response fails one provider instead of discarding the whole claim's evidence.
- A 429 answer is retried once after the wait the provider asks for (60 s at most); Wikipedia does rate-limit.
- API clients no longer follow redirects, which would have forwarded the Google key to another host.
- A page that reviews several claims keeps each rating with its own claim; before, the first rating was applied to all, and
  a rating was lost when the web search had already found the page.
- AAP and Science Feedback's new address are recognised; its old and new addresses count as one publisher.
- The first Tavily query searches only recognised publishers named in `source_tiers.json`; the second stays open to the
  whole web. Still two searches per claim. Broad suffixes such as .gov are not searched, because that returned junk pages.
- Fact-check ratings written as sentences (Full Fact) are read by the stance model. They can only refute a claim, never
  support it, and only when the review is about the same claim (rules version claim-rules-3).
- Pages that debunk a claim quote it, and the quote alone read as support. Page text from fact-checkers, quoted lines and
  passages that mention myths, hoaxes or rumours are now background when they appear to support a claim.
- Interrupted research is counted and labelled as incomplete, not as inconclusive.
- Assessments stored under earlier rules versions are not recomputed; run the research again to update them.

## Known limitations

- English only. spaCy's small model makes entity errors (it labelled "Moon" as a person).
- Classification rules are word-based: "could" or "would" in a past statement reads as speculation, and a report
  of a past prediction ("in 2019 scientists predicted...") is classified as a prediction.
- Stance uses a general NLI model with an uncalibrated 0.7 threshold. It does not compare numbers exactly, and it
  sometimes scores a passage as contradicting when it is only about a different detail.
- Headline matching for syndication is exact after lower-casing and removing punctuation; a rewritten headline with
  rewritten text from another site counts as independent.
- A source shared by several claims has one `retrieved_at`, the latest fetch for any of them.
- Wikipedia alone can never reach supported or contradicted, by design. Configure Tavily for real outcomes.
- Source tiers are a hand-made list of domain names (`source_tiers.json`), not a measure of accuracy.
  Path-level fact-check sections (Reuters Fact Check, AP Fact Check) are classed as news.
- `confidence` is always `null`: there is no labelled claim set to calibrate against yet.
- Research runs one claim at a time on one CPU thread. Tables are created by `create_all`, so a future change
  to these tables needs a migration tool.

## Next: milestone 4, Cross-modal Evidence Fusion

1. Build a small labelled claim set (for example 50 to 100 claims with known answers) and measure false
   supported and false contradicted rates before trusting outcomes; then decide whether confidence can be calibrated.
2. Define one fusion input per investigation: image findings (`image_analyses`) and `claim-report/1` records, joined on `investigation_id`.
3. Link claims to media: OCR or captions from images, so a claim about a picture can meet the detector's finding.
4. Keep fusion rule-based and explainable first, with ablations (image only, text only, both) as the baseline.
5. Add Alembic before changing any existing table.
