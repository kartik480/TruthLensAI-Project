# Judge presentation guide

For the presenting team. Planned for 7 minutes, including a 3-minute demo. If you run over, shorten the architecture part, not the demo.

## 1. Introduction (30 seconds)

> "A real photo can carry a false claim. TruthLens AI checks an image, video or recording, researches the claim in real sources, and shows what agrees, what conflicts and what is missing. It doesn't give a magic score. It gives an investigator evidence they can check."

## 2. The problem

Misleading posts mix true and false parts. The photo may be real while the caption is false, or the claim may be true while the picture is AI-generated. A person needs to check each part and see how they fit together.

## 3. Why one detector is not enough

- An AI-image detector cannot tell whether a claim is true.
- **AI-generated does not mean false, and a real photo does not make a claim true.**
- Detectors make mistakes. In our Reddit test ours wrongly flagged 10.9% of real images, so its score is a hint, not proof.
- A single number hides disagreement between checks.

## 4. The solution

Upload files, type the claim, and get one report: separate findings, linked sources, conflicts, missing evidence and limits.

## 5. Architecture

React in the browser, FastAPI and SQLite behind it, LangGraph for the agents, seven pretrained models on one laptop. Files stay on the computer. Only claim text goes to the search services: Wikipedia, Tavily and Google Fact Check. Details: [FINAL_SYSTEM_ARCHITECTURE.md](FINAL_SYSTEM_ARCHITECTURE.md).

## 6. What is checked

| Input | Checks |
|---|---|
| Image | AI-generation score, metadata, file integrity, and whether it shares a topic with the claim |
| Video | 12 sampled frames and the sound. Not motion or lip sync |
| Audio | Signs of a synthetic voice. Speech is not turned into text |
| Claim | Split into statements, searched, and each passage sorted as supporting, contradicting or background |

## 7. The agents

One coordinator directs six agents: claim verification, image analysis (which also handles video and audio), source research, provenance, evidence reasoning and report. A step with a problem is tried at most twice. If it still cannot finish, the run is marked "Partial" and the report says what is missing. The agents follow fixed rules and use no language model.

## 8. Evidence fusion (CEF)

Fixed, visible rules turn all findings into one of six assessments. The report lists every finding behind the result.

A claim counts as supported or contradicted only with one primary source, or with two independent recognised sources of which at least one is strong. Copies of the same article count once.

**CEF is a rule-based baseline. Its accuracy has not been measured, and it has not been compared with other methods.**

## 9. Results

| Check | Result | Trust |
|---|---|---|
| AI-image detector, 1,250 Reddit images | Flagged 65.5% of AI images and 10.9% of real ones | Measured on one sample. Not a rate for AI images in general |
| Claims | 43 of 50 correct. On researched claims, 35 of 42 | **Provisional.** No person has checked the labels |
| Image-claim match, 91 photos | 100% of own captions related, 94.6% of wrong captions unrelated | Small, easy development check |
| Video, 2 test clips | 0 of 12 frames flagged in the real-image clip, 8 of 12 in the AI-image clip | Far too small for an accuracy figure |
| Modern AI voices | **0 of 40 caught** | Small development check, one voice generator |

> "We show the voice result because it is bad. A tool about trust has to be honest about where it fails."

## 10. Live demo (3 minutes)

Have finished runs open in other tabs. Commands and fallbacks: [FINAL_DEMO_BACKUP_PLAN.md](FINAL_DEMO_BACKUP_PLAN.md).

1. Start the camel photo with "This photo shows a dromedary camel. The Eiffel Tower was completed in 1899." Say: "The photo is real. One of these claims isn't."
2. Point at the steps while it runs. After one minute, switch to the finished run.
3. Show the assessment, "Sources contradict the claim", and "Why this is uncertain".
4. Open one contradicting source. It gives 1889.
5. Click the Eiffel Tower claim in the evidence graph.
6. Show the AI image result (`ai_valley_hidream.webp`): "This picture is AI-generated and the app flags it. It's an easy case. In our test on one sample of Reddit images it flagged 65.5% of the AI ones, and other images may give other results. So we call this a sign, not proof."
7. Download the report.

Show video and audio only if asked.

## 11. Limitations to say openly

- Every AI score is an indicator, not proof.
- The video check is not full deepfake detection. Face swaps were not tested.
- The audio check is not a reliable voice-clone detector.
- The image-claim match compares topics, not places or dates.
- Many claims end as "Not enough evidence to decide", including some true ones.
- English only, no login, one investigation at a time.

## 12. What comes next

1. Human-checked claim labels and a new, harder test set.
2. A stronger voice model, tested on current generators.
3. A labelled set of complete cases, to compare CEF with simpler methods.
4. Tests on real face-swap videos.

## 13. Likely questions

| Question | Answer |
|---|---|
| How accurate is it? | "It depends on the part. In one test on 1,250 Reddit images, the image detector flagged 65.5% of the AI images and wrongly flagged 10.9% of the real ones. Other images may give other results. Claims scored 43 of 50, but no person has checked those labels. We have no figure for the whole system." |
| Does it detect deepfakes? | "It looks for signs of AI generation in single frames. It doesn't examine motion or lip sync, and we haven't tested face swaps." |
| Can it catch cloned voices? | "Not reliably. It missed all 40 modern AI voices we tested, so it never calls a voice genuine." |
| Why is an AI image "inconclusive"? | "We flag at 80% or more. In between, we say we are not sure, because accusing a real photo does harm." |
| Is CEF better than other methods? | "We haven't tested that. What it offers today is that every rule and source is visible." |
| Did you train the models? | "No. All seven are pretrained. We compared candidates, set cut-offs, and built the workflow, rules and reports." |
| Then what is new here? | "Checking media and claims separately, comparing them, and showing conflicts and gaps instead of one score." |
| Why not ask a chatbot? | "Our findings come from stored passages with links, and the same evidence always gives the same assessment. No language model writes them." |
| Why call them agents without a language model? | "Each has its own job, status and retry, and a coordinator picks the next step. Fixed rules make them predictable." |
| What if a source is wrong? | "Unknown sites don't count, and copies count once. One primary source can be enough, so a mistake there would mislead us. That's why a person reviews the result." |
| Where did the claim engine fail? | "Seven of 50. It called no false claim supported. It wrongly contradicted one claim, about a pumpkin in Kerala, because it read stories about other pumpkins." |
| What if a search service is down? | "The run is marked Partial and the report names the service. We tested that with all three blocked." |
| What about privacy? | "Files stay on the computer. The claim text goes to the search services." |
| Can it be used commercially? | "Our code is Apache-2.0 and the models are MIT or Apache-2.0. Some training data has non-commercial terms, and the search services limit how results are stored and shown. We would settle both first." |
| Can it scale? | "Not yet. It runs one investigation at a time and has no login. Those come first." |

If you don't know: "We haven't measured that, so I won't guess."

**Do not say:** "detects deepfakes", "86% accurate" without "provisional", "our AI model", "proves it is fake", or "better than existing tools".
