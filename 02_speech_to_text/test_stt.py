"""Checks STT with computer-generated speech, noise and silence.

Run: python 02_speech_to_text/test_stt.py
"""
import io
import re
import wave
from pathlib import Path

import numpy as np
from piper_tts import PiperVoice

from stt import transcribe

VOICE = Path(__file__).resolve().parent.parent / "models/piper/en_US-ryan-high.onnx"
SENTENCES = [
    "Hey Ultron, what is the weather in Paris tomorrow?",
    "Please calculate the total cost of three tickets and save it as a task.",
    "What does your privacy policy say about reading my files?",
]


def wav(samples: np.ndarray, rate: int) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(rate)
        f.writeframes(np.clip(samples, -32768, 32767).astype("<i2").tobytes())
    return buffer.getvalue()


def words(text: str) -> list[str]:
    text = text.lower().replace("3", "three")
    return re.findall(r"[a-z0-9']+", text)


def errors(expected: list[str], heard: list[str]) -> int:
    """Word-level edit distance: substitutions, insertions and deletions."""
    row = list(range(len(heard) + 1))
    for i, a in enumerate(expected, 1):
        previous, row[0] = row[0], i
        for j, b in enumerate(heard, 1):
            previous, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, previous + (a != b))
    return row[-1]


if __name__ == "__main__":
    voice = PiperVoice.load(str(VOICE))
    rng = np.random.default_rng(0)
    wrong = total = 0
    for sentence in SENTENCES:
        chunks = list(voice.synthesize(sentence))
        rate = chunks[0].sample_rate
        clean = np.concatenate([c.audio_int16_array for c in chunks]).astype(float)
        noisy = clean + rng.normal(0, clean.std() * 0.18, clean.size)  # about 15 dB SNR
        for name, samples in (("clean", clean), ("noisy", noisy)):
            r = transcribe(wav(samples, rate))
            e = errors(words(sentence), words(r["text"]))
            wrong, total = wrong + e, total + len(words(sentence))
            print(f"{name}: {r['stt_seconds']}s for {r['audio_seconds']}s, {e} word errors: {r['text']}")
    print(f"Word error rate: {wrong / total:.1%}")

    silence = transcribe(wav(rng.normal(0, 20, 48000), 16000))["text"]
    print("Silence gives:", repr(silence))
    assert wrong / total <= 0.10, "too many word errors"
    assert silence == "", "words were invented from silence"
    print("PASS")
