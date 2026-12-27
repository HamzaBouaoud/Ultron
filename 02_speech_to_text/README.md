# Step 2: Ears (speech to text)

Turns your voice into text with Whisper, running on this PC.

## Try it

```powershell
.venv\Scripts\python.exe 02_speech_to_text\record.py 5
```

Speak for 5 seconds and check the text. To run the automatic test:

```powershell
.venv\Scripts\python.exe 02_speech_to_text\test_stt.py
```

## How it works

1. The microphone records 16,000 samples per second, the rate Whisper expects.
2. Voice Activity Detection (VAD) removes silence.
3. Whisper turns the sound into a spectrogram, a picture of its frequencies.
4. Its decoder predicts the text piece by piece.

## Questions the teacher may ask

- **Why Whisper small?** It is a middle size: more accurate than tiny or base,
  lighter than medium or large.
- **Why on the CPU?** The GPU has 6 GB, which is kept for the local LLM.
- **What is int8?** The model's numbers are stored in 8 bits, so it uses less
  memory and runs faster, with a small possible loss of accuracy.
- **Why remove silence?** Whisper can invent words when it hears none.
- **What is beam size 5?** It keeps the 5 best candidate sentences while decoding.

## Test result (2026-12-24)

Three computer-generated sentences, clean and with added noise: 0% word error
rate, about 2 seconds each. Silence gave no text. A human voice in a real room is
harder, so test with your own voice before the exam.
