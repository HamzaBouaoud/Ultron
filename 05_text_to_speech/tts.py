"""Ultron's voice: local Piper speech plus effects that make it deep and metallic.

Hear it:       python 05_text_to_speech/tts.py "I am online."
Make samples:  python 05_text_to_speech/tts.py --samples
"""
import io
import sys
import threading
import wave
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
from piper_tts import PiperVoice, SynthesisConfig
from scipy.signal import butter, fftconvolve, lfilter, resample_poly, sosfilt

from speech_text import sentences

ROOT = Path(__file__).resolve().parent.parent
MODEL = ROOT / "models" / "piper" / "en_US-ryan-high.onnx"
lock = threading.Lock()  # one sentence at a time


@dataclass(frozen=True)
class Style:
    pitch: int      # percent of the normal pitch; lower is deeper
    pace: float     # above 1 is slower
    under: float    # volume of a second voice one octave below
    metal: float    # strength of the short echoes that ring like metal
    ring: float     # amount of robotic buzz
    drive: float    # distortion; adds grit
    room: float     # amount of echo from a large hall


STYLES = {
    "titan": Style(pitch=80, pace=1.06, under=0.18, metal=0.30, ring=0.00, drive=1.3, room=0.10),
    "steel": Style(pitch=82, pace=1.04, under=0.22, metal=0.55, ring=0.12, drive=1.7, room=0.08),
    "overlord": Style(pitch=74, pace=1.08, under=0.32, metal=0.45, ring=0.18, drive=2.0, room=0.14),
}
DEFAULT = "steel"


@lru_cache(maxsize=1)
def get_voice() -> PiperVoice:
    if not MODEL.exists():
        raise FileNotFoundError(f"Voice model not found: {MODEL}")
    return PiperVoice.load(str(MODEL))


@lru_cache(maxsize=4)
def hall(rate: int) -> np.ndarray:
    """An artificial hall echo: noise that fades out over a third of a second."""
    t = np.arange(int(rate * 0.35)) / rate
    echo = np.random.default_rng(7).normal(size=t.size) * np.exp(-t * 16)
    echo[: int(rate * 0.012)] = 0
    return echo / np.sqrt((echo**2).sum())


def level(x: np.ndarray) -> float:
    return float(np.sqrt(np.mean(x**2))) + 1e-9


def effects(voice: np.ndarray, rate: int, style: Style) -> np.ndarray:
    """voice was spoken fast; stretching it back lowers the pitch without other artifacts."""
    x = resample_poly(voice, 100, style.pitch)
    x = np.concatenate([x, np.zeros(int(rate * 0.25))])  # space for the echo to fade
    t = np.arange(x.size) / rate

    if style.under:
        x = x + style.under * octave_down(x, rate)
    if style.metal:
        ringing = np.zeros_like(x)
        for milliseconds, sign in ((2.9, 1), (4.7, -1), (7.3, 1)):
            delay = int(rate * milliseconds / 1000)
            a = np.zeros(delay + 1)
            a[0], a[delay] = 1, -0.6 * sign
            ringing += lfilter([1], a, x)
        ringing *= level(x) / level(ringing)
        x = x + style.metal * ringing
    if style.ring:
        x = (1 - style.ring) * x + style.ring * x * np.sin(2 * np.pi * 55 * t) * 1.4
    x = sosfilt(butter(2, 60, "highpass", fs=rate, output="sos"), x)
    x = x + 0.35 * sosfilt(butter(2, [90, 220], "bandpass", fs=rate, output="sos"), x)
    x = x + 0.30 * sosfilt(butter(2, [2200, 5000], "bandpass", fs=rate, output="sos"), x)
    x = np.tanh(style.drive * x / (level(x) * 6))
    if style.room:
        wet = fftconvolve(x, hall(rate))[: x.size]
        x = x + style.room * wet * level(x) / level(wet) * 2
    x = x / level(x) * 0.13                       # same loudness for every sentence
    x = np.where(np.abs(x) > 0.7, np.sign(x) * (0.7 + 0.28 * np.tanh((np.abs(x) - 0.7) / 0.28)), x)
    fade = int(rate * 0.05)
    x[-fade:] *= np.linspace(1, 0, fade)
    return x


def octave_down(x: np.ndarray, rate: int) -> np.ndarray:
    """Same length, half the pitch: overlapping windows, each read at half speed."""
    size = int(rate * 0.06) // 2 * 2
    hop = size // 2
    window = np.hanning(size + 1)[:size]
    out = np.zeros(x.size + size)
    padded = np.concatenate([x, np.zeros(size)])
    read = np.arange(size) / 2
    for start in range(0, x.size, hop):
        out[start:start + size] += window * np.interp(read, np.arange(size), padded[start:start + size])
    return sosfilt(butter(4, 900, "lowpass", fs=rate, output="sos"), out[: x.size])


def speak(text: str, style: str = DEFAULT) -> tuple[np.ndarray, int]:
    """Speech for an already split sentence or a whole answer: samples and sample rate."""
    chosen = STYLES[style]
    config = SynthesisConfig(length_scale=chosen.pace * chosen.pitch / 100)
    parts, rate = [], 22050
    with lock:
        for sentence in sentences(text):
            chunks = list(get_voice().synthesize(sentence, config))
            if chunks:
                rate = chunks[0].sample_rate
                raw = np.concatenate([c.audio_float_array for c in chunks]).astype(float)
                parts.append(effects(raw, rate, chosen))
    return (np.concatenate(parts) if parts else np.zeros(0)), rate


def to_wav(samples: np.ndarray, rate: int) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(rate)
        f.writeframes((np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes())
    return buffer.getvalue()


if __name__ == "__main__":
    if sys.argv[1:] == ["--samples"]:
        folder = Path(__file__).parent / "samples"
        folder.mkdir(exist_ok=True)
        line = ("I am Ultron. I have read your documents, and I have checked the sky over Paris. "
                "Rain is coming at noon. Ask me anything.")
        for name in STYLES:
            (folder / f"{name}.wav").write_bytes(to_wav(*speak(line, name)))
            print("made", folder / f"{name}.wav")
    else:
        import sounddevice
        samples, rate = speak(" ".join(sys.argv[1:]) or "I am Ultron. I am online.")
        sounddevice.play(samples, rate)
        sounddevice.wait()
