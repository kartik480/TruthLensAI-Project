# Demo backup plan

For whoever runs the laptop. Keep this open or printed.

## Start

```powershell
# Window 1
cd "D:\TruthLensAI(Project)\backend"
$env:HF_HUB_OFFLINE = "1"
.venv\Scripts\python -m uvicorn app.main:app --port 8010
```

```powershell
# Window 2
cd "D:\TruthLensAI(Project)\frontend"
npm run dev
```

Open http://localhost:5173. The bottom left corner should say "API connected".

## Demo files

In `D:\TruthLensAI-Demo-Files`. They are not in the repository. Keep a copy on a USB stick.

| File | Type this claim | Result on 29 December | May it be shown? |
|---|---|---|---|
| `camel.jpg` | This photo shows a dromedary camel. The Eiffel Tower was completed in 1899. | Sources contradict the claim | Yes, with credit |
| `speech.wav` | Frederic Leighton was a French painter. | Sources contradict the claim. Voice: inconclusive | Yes, with credit |
| `waterfall.webm` | Angel Falls in Venezuela is the tallest waterfall in the world. | Not enough evidence to decide | Yes, with credit. Say that the clip shows a waterfall in Bali, not Angel Falls |
| `ai_valley_hidream.webp` | None | Media shows signs of being AI-generated, over 98%. It looks like a painting and is an easy case | Yes. CC0, credit optional |

**Do not show `ai.jpg`,** which is still in the folder. It comes from a test set with non-commercial or unclear terms.

**Credits**

- Photo: "Camelus dromedarius - Réserve africaine de Sigean 01" by H. Zell, [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Camelus_dromedarius_-_R%C3%A9serve_africaine_de_Sigean_01.jpg), [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0).
- Video: "[Belong Waterfall video MRD](https://commons.wikimedia.org/wiki/File:Belong_Waterfall_video_MRD.webm)" by Mike Dickison, Wikimedia Commons, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0).
- Speech: [LibriSpeech](https://www.openslr.org/12/), prepared by Vassil Panayotov with the assistance of Daniel Povey, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0).
- AI image: "[Scenic Valley in the Afternoon (HiDream-I1-Dev)](https://commons.wikimedia.org/wiki/File:Scenic_Valley_in_the_Afternoon_(HiDream-I1-Dev).webp)" by VulcanSphere, CC0 1.0.

All credits: [ATTRIBUTION.md](ATTRIBUTION.md).

## Before the judges arrive

**The real database is empty until you do this.**

1. Run every example once, one after another. Allow a minute each.
2. Check that each finished without "Partial".
3. Open the finished camel run in its own browser tab and leave it open.
4. Download its report and copy it to the USB stick. It opens without the app or the internet.
5. Keep both windows open, plug in the charger and turn off sleep mode.

## If something goes wrong

| Problem | What to do | What to say |
|---|---|---|
| A run takes more than a minute | Switch to the finished tab. The run continues by itself | "It is searching live sources. Here is the same one, finished." |
| No internet | Show the finished run. A new run still checks the files and ends as "Partial" (25 to 26 seconds in our tests) | "The app tells you when research is missing. It doesn't invent sources." |
| One search service fails | Open "Why this is uncertain", which names the service. Later, use "Run again" | "It shows which source it could not check." |
| "Cannot reach the TruthLens API" | Start window 1 again. The page reconnects and the unfinished run continues | "The work so far is saved." |
| A model does not load | Close window 1, open a new one, and start **without** the `HF_HUB_OFFLINE` line, with internet on | Continue with the finished run |
| Graphics card problem | Nothing. The app switches to the processor. The camel case took 22 seconds that way | |
| "Port already in use" | Close the older window. See the [README](../README.md#troubleshooting-windows) | |
| The laptop fails | Open the saved report from the USB stick on any computer | "This is the report the app produces." |

Blocked internet, all services failing, the reconnect and processor-only mode were tested on 29 December. One service failing alone, a failed model download, a full graphics-card failure in the app and Wi-Fi switched off for real were not. Automated tests cover the switch to the processor and a single failing service.

## Do not

- Restart the backend just before presenting. Models load again.
- Show `backend/.env`. It contains the keys.
- Change code or update packages on the day.
