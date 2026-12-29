"""Checks that only the wake word opens Ultron. Nothing is opened, and the microphone and internet
are not used. Run: .venv\\Scripts\\python.exe 08_enhancements\\test_waker.py"""
import time

import numpy as np
from piper_tts import PiperVoice, SynthesisConfig
from scipy.signal import butter, lfilter, resample_poly

import waker
from waker import RATE, ROOT
from wake import WakeWord

YES = ["Hey Ultron.", "Hey Ultron, what time is it?", "Hey Ultron, wake up.", "Hey Ultron, are you there?"]
NO = ["Hey Elton, how are you?", "I watched a film about robots last night.", "The neutron is a particle.",
      "Hey, are you on the train?", "Okay, turn on the light.", "Hey Bertrand, come here.", "It costs an ultra low price."]
voice = PiperVoice.load(str(ROOT / "models" / "piper" / "en_US-ryan-high.onnx"))
noise = np.random.default_rng(1)
word = WakeWord()
waker.log = lambda text: None      # the tests stay out of the real log
passed = total = 0


def check(name, ok, note=""):
    global passed, total
    total += 1
    passed += bool(ok)
    print("PASS" if ok else "FAIL", name, note)


def say(text, speed=1.0, loud=1.0):
    x = np.concatenate([c.audio_float_array for c in voice.synthesize(text, SynthesisConfig(length_scale=speed))])
    x = np.concatenate([np.zeros(RATE), resample_poly(x, RATE, voice.config.sample_rate) * loud, np.zeros(RATE)])
    return (np.clip(x + noise.normal(0, 0.002, x.size), -1, 1) * 32767).astype(np.int16)


def hear(x):
    return waker.heard((x[i:i + waker.STEP] for i in range(0, len(x) - waker.STEP, waker.STEP)), word)


found = [(text, hear(say(text, speed, loud))) for text in YES for speed, loud in ((0.9, 1), (1, 0.4), (1.15, 1))]
right = [sound is not None and waker.named(sound) for _, sound in found]
check("opens for the wake word", sum(right) >= len(right) - 1, f"{sum(right)} of {len(right)}, the network heard {sum(s is not None for _, s in found)}")

wrong = [text for text in NO for speed in (0.9, 1.1) if (sound := hear(say(text, speed))) is not None and waker.named(sound)]
check("stays closed for other sentences", not wrong, wrong)
# If the network were wrong, Whisper must still say no.
check("Whisper alone also refuses them", not (wrong := [t for t in NO if waker.named(say(t)[-int(waker.KEEP * RATE):])]), wrong)


def band(low, high, loud):
    x = lfilter(*butter(2, [low / 8000, high / 8000], "band"), noise.normal(0, 1, 3 * RATE))
    return x / np.sqrt(np.mean(x ** 2)) * loud


def clicks(count, loud):
    x = band(100, 5000, 0.001)
    for at in noise.integers(0, x.size - 800, count):
        x[at:at + 800] += noise.normal(0, loud, 800) * np.exp(-np.arange(800) / 120)
    return x


# On 2026-12-29 Ultron opened by itself, because Whisper wrote "Ultron" for noises like these.
t = np.arange(3 * RATE) / RATE
NOISES = {"near silence": band(50, 7000, 0.0008), "hiss": band(500, 7000, 0.004), "fan": band(60, 600, 0.02),
          "loud fan": band(60, 900, 0.08), "hum": 0.03 * np.sin(2 * np.pi * 50 * t) + band(50, 5000, 0.001),
          "keyboard": clicks(18, 0.1), "knocks": clicks(4, 0.4),
          "music": 0.05 * np.sin(2 * np.pi * 220 * t) * (1 + np.sin(4 * np.pi * t)) + 0.03 * np.sin(2 * np.pi * 330 * t)}
wrong = [name for name, x in NOISES.items() if waker.named((np.clip(x, -1, 1) * 32767).astype(np.int16))]
check("noise is not a name", not wrong, wrong)
check("silence does nothing", hear(np.zeros(RATE * 3, dtype=np.int16)) is None)

sound = next(s for _, s in found if s is not None)
start = time.perf_counter()
check("the check in its own process", waker.is_name(sound), f"{time.perf_counter() - start:.1f} s")
print(f"{passed}/{total} passed")
