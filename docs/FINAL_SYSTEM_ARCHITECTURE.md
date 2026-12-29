# Final system architecture

Version 0.4.0. Claim engine details: [architecture.md](architecture.md). Endpoints: [api.md](api.md).

```
React dashboard (5173)
   |  /api
FastAPI (8010) ── SQLite + files in storage/
   |
Master Investigation Agent (LangGraph)
   ├─ Claim Verification ── Source Research ─┐
   ├─ Image Analysis (image, video, audio) ──┤
   └─ Provenance ────────────────────────────┤
                         Evidence Reasoning (CEF)
                                  |
                          Report Generation
```

## Agents

The agents are fixed program steps that call the existing services. They do not use a language model.

| Agent | Work | Code |
|---|---|---|
| Master Investigation | Chooses the next agent, retries, records each step | `agents/workflow.py` |
| Claim Verification | Splits text into statements and finds the checkable ones | `services/claims/` |
| Source Research | Searches, reads and rates sources | `services/claims/` |
| Image Analysis | Authenticity of each file, and image-claim match | `models/image`, `models/video`, `models/audio` |
| Provenance | Metadata, dates, places, repeated files | `services/provenance.py` |
| Evidence Reasoning | Combines the findings | `cef/fusion.py` |
| Report Generation | Builds the report and graph, checks every cited source | `services/report.py` |

- Each agent gets at most two attempts. If it still fails, the others continue and the run is marked partial.
- Runs wait in line and are done one at a time.
- Progress is saved after each step. Unfinished runs resume when the API restarts.

## Media checks

| Type | Steps |
|---|---|
| Image | Metadata, integrity, forensic hints, AI detector |
| Video | 12 evenly spaced frames, face boxes, AI detector on each frame, summary; the sound goes through the audio check |
| Audio | Convert to 16 kHz, sound measurements, up to six 8-second sections scored |

## Data

SQLite. The sprint added one table, `investigation_runs`, for the steps and report of each run. Video and audio findings use the existing `image_analyses` table. The evidence graph is built from saved records, so no graph database is needed.

## Hardware

| | Tested on |
|---|---|
| GPU | RTX 3050 Laptop, 4 GB; 1.9 GB in use after two runs on 28 December |
| RAM | 16 GB; the API used about 3.3 GB |
| CPU only | Works. On first use, including loading: image match 13 s, audio 4 s, video 4 s for the test files |

One worker thread handles media, one claims and one runs, so only one file uses the GPU at a time.

## Safety

- File type is read from the content, and damaged files are refused.
- Reports escape all text from users and sources.
- Claims are sent to the search providers. Files never leave the computer. For the place check, only the place name goes to Wikipedia.
- There is no login. Keep the API on 127.0.0.1.
