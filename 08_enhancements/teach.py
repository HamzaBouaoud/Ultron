"""Teaches Ultron your own "Hey Ultron". Start it with teach_ultron.cmd.

It records you ten times, and six normal sentences, into storage/my_voice. The recordings stay on this
PC. Three of the ten are kept out of the training, to test on. The new network is only kept if it
hears you at least as well as the old one.
"""
import ctypes
import shutil
import subprocess
import sys
import time
import wave
from pathlib import Path

import numpy as np

import waker
from wake import TRAINED, WakeWord

ROOT = waker.ROOT
RATE = waker.RATE
MINE = ROOT / "storage" / "my_voice"
TEST = MINE / "test"             # the training does not look in here
OLD = ROOT / "storage" / "hey_ultron_before.npz"
HOW = ["normally", "normally", "a little faster", "slowly", "quietly", "loudly", "from further away",
       "normally", "a little faster", "from further away"]
KEPT_OUT = (2, 7, 10)
SENTENCES = ["What is the weather like today?", "I will call you back in five minutes.", "Hey, are you coming with us?",
             "Can you turn the music down?", "The neutron is a small particle.", "Say anything you like, in your own language."]


def record(seconds: float) -> np.ndarray:
    import sounddevice as sd

    sound = sd.rec(int(seconds * RATE), samplerate=RATE, channels=1, dtype="int16")
    sd.wait()
    return sound[:, 0]


def spoken(sound: np.ndarray) -> np.ndarray | None:
    """Only the part with the voice, or None if nobody spoke."""
    from faster_whisper.vad import VadOptions, get_speech_timestamps

    voice = get_speech_timestamps(sound.astype(np.float32) / 32768, VadOptions(min_speech_duration_ms=200, speech_pad_ms=60))
    if not voice or voice[-1]["end"] - voice[0]["start"] < 0.3 * RATE:
        return None
    return sound[voice[0]["start"]:voice[-1]["end"]]


def ask(text: str, seconds: float, file: Path) -> None:
    while True:
        input(f"\n{text}\n   Press Enter, then speak... ")
        time.sleep(0.25)         # so the key is not heard
        print("   Listening", flush=True)
        sound = spoken(record(seconds))
        if sound is not None:
            break
        print("   I did not hear you. Once more, please.")
    with wave.open(str(file), "wb") as out:
        out.setparams((1, 2, RATE, 0, "NONE", ""))
        out.writeframes(sound.astype("<i2").tobytes())
    print("   Good.")


def hears(files) -> int:
    """How many of these recordings the current network hears."""
    word, count = WakeWord(), 0
    for file in files:
        with wave.open(str(file)) as f:
            sound = np.frombuffer(f.readframes(f.getnframes()), "<i2")
        sound = np.concatenate([np.zeros(2 * RATE, "<i2"), sound, np.zeros(RATE, "<i2")])
        word.reset()
        count += any([word.feed(sound[i:i + waker.STEP]) for i in range(0, len(sound) - waker.STEP, waker.STEP)])
    return count


def main() -> None:
    ctypes.windll.kernel32.SetPriorityClass(ctypes.c_void_p(-1), 0x00004000)     # the training gives way to games
    TEST.mkdir(parents=True, exist_ok=True)
    print('Ultron will learn how you say "Hey Ultron". It takes about two minutes of speaking,')
    print("then several minutes of learning. The recordings stay on this PC, in storage\\my_voice.")
    for i, how in enumerate(HOW, 1):
        ask(f'{i} of {len(HOW)}. Say "Hey Ultron" {how}.', 3, (TEST if i in KEPT_OUT else MINE) / f"yes-me-{i}.wav")
    for i, text in enumerate(SENTENCES, 1):
        ask(f"Sentence {i} of {len(SENTENCES)}: {text}", 5, MINE / f"talk-me-{i}.wav")

    learned, kept = sorted(MINE.glob("yes-me-*.wav")), sorted(TEST.glob("yes-me-*.wav"))
    before, before_all = hears(kept), hears(learned + kept)
    print(f"\nUntil now it heard {before_all} of your {len(learned + kept)}. Learning, this takes several minutes...", flush=True)
    shutil.copy2(TRAINED, OLD)
    done = subprocess.run([sys.executable, "-W", "ignore", str(Path(__file__).with_name("train_wake.py"))])
    after = hears(kept) if done.returncode == 0 else -1
    wrong = hears(sorted(MINE.glob("talk-me-*.wav"))) if after >= 0 else 0
    if after < before or wrong:
        shutil.copy2(OLD, TRAINED)
        print("\nThe new version was not better, so I kept the old one.")
    else:
        print(f"\nDone. It now hears {hears(learned + kept)} of your {len(learned + kept)}, and {after} of the {len(kept)} it did not learn from.")


if __name__ == "__main__":
    main()
