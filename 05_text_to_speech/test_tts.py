"""Checks text cleaning, then whether Whisper understands each voice style.

Run: python 05_text_to_speech/test_tts.py          (everything, about a minute)
     python 05_text_to_speech/test_tts.py text     (cleaning only, instant)
     python 05_text_to_speech/test_tts.py steel    (one style)
"""
import re
import sys
import time
from pathlib import Path

from speech_text import clean, sentences

CASES = [
    ("**Hello**, *you* and __them__", "Hello, you and them."),
    ("# Title\n\nSome text.", "Title. Some text."),
    ("- first\n- second", "first. second."),
    ("1. Open it\n2. Close it", "1: Open it. 2: Close it."),
    ("See [the guide](https://example.com/a_b).", "See the guide."),
    ("Go to https://example.com/x.", "Go to a link."),
    ("Run this:\n```python\nprint('hi')\n```\nDone.", "Run this: The code is on the screen. Done."),
    ("Use `my_file.txt` now.", "Use my file.txt now."),
    ("| City | Sky |\n|---|---|\n| Paris | rain |", "City, Sky. Paris, rain."),
    ("It is -3°C, wind 12 km/h, 80% rain.", "It is minus 3 degrees Celsius, wind 12 kilometers per hour, 80 percent rain."),
    ("3 * 4 = 12", "3 times 4 equals 12."),
    ("2*3*4", "2 times 3 times 4."),
    ("snake_case_name stays", "snake case name stays."),
    ("Done \U0001F600!", "Done!"),
    ("Pets, e.g. cats &amp; dogs.", "Pets, for example cats and dogs."),
    ("If a < b then stop.", "If a b then stop."),
    ("***", ""),
    ("", ""),
]
SPLITS = [
    ("Pi is close to 3.14, as far as I know. Dr. Smith agrees with that number.", 2),
    ("Yes. That is correct and I am sure of it.", 1),
    ("word " * 200, 4),
    ("", 0),
]
LINES = [
    "According to the Ultron User Guide, I remember the last ten exchanges from this session.",
    "It is raining in Paris, with a light wind from the west.",
    "I saved the task called buy milk for tomorrow morning.",
    "My documents do not say, so I will not guess.",
]


def check_text() -> bool:
    wrong = 0
    for source, expected in CASES:
        if (got := clean(source)) != expected:
            wrong += 1
            print(f"FAIL {source!r}\n  expected {expected!r}\n  got      {got!r}")
    for source, count in SPLITS:
        parts = sentences(source)
        if len(parts) != count or any(len(p) > 280 for p in parts):
            wrong += 1
            print(f"FAIL split {source[:40]!r}: {len(parts)} parts, expected {count}")
    total = len(CASES) + len(SPLITS)
    print(f"Text cleaning: {total - wrong}/{total}")
    return wrong == 0


def check_style(style: str) -> bool:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "02_speech_to_text"))
    from stt import transcribe
    from test_stt import errors, words
    from tts import speak, to_wav

    speak("Warming up.", style)
    wrong = total = 0
    made = length = 0.0
    for line in LINES:
        start = time.perf_counter()
        samples, rate = speak(line, style)
        made += time.perf_counter() - start
        length += samples.size / rate
        heard = transcribe(to_wav(samples, rate))["text"]
        heard = re.sub(r"\b10\b", "ten", heard)
        bad = errors(words(line), words(heard))
        wrong, total = wrong + bad, total + len(words(line))
        if bad:
            print(f"  {style}: {bad} wrong: {heard}")
        assert abs(samples).max() < 1, "the sound is clipped"
    rate_ = wrong / total
    print(f"{style}: word error rate {rate_:.1%}, {made / len(LINES):.2f}s to make "
          f"{length / len(LINES):.1f}s of speech")
    return rate_ <= 0.10


if __name__ == "__main__":
    choice = sys.argv[1] if len(sys.argv) > 1 else "all"
    good = [check_text()] if choice in ("all", "text") else []
    if choice != "text":
        from tts import STYLES
        good += [check_style(s) for s in (STYLES if choice == "all" else [choice])]
    print("PASS" if all(good) else "FAIL")
    sys.exit(not all(good))
