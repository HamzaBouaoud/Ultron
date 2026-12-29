# Step 5: Mouth (text to speech)

Ultron speaks with one voice: Fish Audio, with the voice model named in `.env`
(`FISH_MODEL_ID`). The app plays the sound while it is still being made.

## Try it

Start Ultron and ask something. To change the voice, put another Fish Audio model ID in
`.env`. No restart is needed. Each answer has a **Replay** button.

Run the text cleaning tests, which also check the spare voice:

```powershell
.venv\Scripts\python.exe 05_text_to_speech\test_tts.py
```

## How it works

1. `speech_text.py` removes Markdown, code, links and emojis, and turns symbols into
   words: "21°C" becomes "21 degrees Celsius".
2. `fish.py` sends the answer to Fish Audio and receives sound piece by piece.
3. It keeps the loudness steady, because some answers arrive louder than others.
4. `POST /speech/stream` passes the pieces on, and the app plays them one after another.
   The text appears when the voice starts, or after 2.5 seconds at the latest.

`tts.py` is a spare offline voice made with Piper and effects. The app does not use it.
The user wanted one voice, so Ultron does not switch if Fish Audio fails.

## Questions the teacher may ask

- **Why remove Markdown?** Otherwise the voice could read out signs such as "**" or "#".
- **Why stream?** Waiting for a whole sentence took 1.4 to 2.4 s. The first sound arrives
  after about 0.4 s.
- **What if Fish Audio fails?** If there is no sound after 3 seconds, a second request
  starts beside the first, then a third. The first one with sound is used. After 30
  seconds Ultron stops trying and says why on the screen. The answer can still be read.
- **What is sent to Fish Audio?** Only the text of spoken answers.
  Nothing is sent while Ultron is muted. Replay uses the sound already in memory.

## Test results (2026-12-24)

| Test | Result |
|---|---|
| Text cleaning and splitting | 22/22 |
| Text and voice appear together in the app | 0 ms apart; voice ready 0.3 to 0.5 s after the answer |
| Replay | Starts after 5 ms |
| Words Whisper misheard in four Fish Audio sentences | One, the city name Rabat |

## Limits

- The voice needs internet, and speaks English only here.
- The voice was made and shared by another Fish Audio user. Its page does not say it is
  licensed. It is an imitation of a film character, so ask before publishing recordings.
- `s3-pro-free` is the free version for testing, with fair-use limits. If it hangs, Ultron uses
  `s2.1-pro-free`, which is also free and has the same voice.
