"""Plays made-up conversations to the listener, piece by piece, as the app does.

Run: .venv\\Scripts\\python.exe 08_enhancements\\test_listener.py
"""
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
for folder in ("02_speech_to_text", "05_text_to_speech"):
    sys.path.insert(0, str(ROOT / folder))
import tts  # noqa: E402
from listener import RATE, Listener, is_echo, split_wake  # noqa: E402
from scipy.signal import resample_poly  # noqa: E402

rng = np.random.default_rng(5)
results = []


def check(name: str, ok: bool, note: object = "") -> None:
    results.append(bool(ok))
    print(f"{'PASS' if ok else 'FAIL'}  {name}  {note}", flush=True)


def human(text: str, pitch: float = 1.0) -> np.ndarray:
    raw = np.concatenate([c.audio_float_array for c in tts.get_voice().synthesize(text)])
    return resample_poly(raw, int(320 * pitch), 441) * 0.5


def ultron(text: str) -> np.ndarray:
    samples, rate = tts.speak(text)
    return resample_poly(samples, 320, 441 * rate // 22050)


def pause(seconds: float) -> np.ndarray:
    return np.zeros(int(RATE * seconds))


def run(listener: Listener, sound: np.ndarray, mode: str, take: str) -> list[tuple[str, float]]:
    """Feed sound in 100 ms pieces and follow the events like the app."""
    pcm = (np.clip(sound + rng.normal(size=len(sound)) * 0.002, -1, 1) * 32767).astype("<i2")
    events = []
    for i in range(0, len(pcm), 1600):
        event = listener.feed(mode, take, pcm[i:i + 1600].tobytes())
        if event:
            events.append((event, round((i + 1600) / RATE, 1)))
            if event in ("wake", "speech"):
                mode = "command"
            else:
                break
    return events


if __name__ == "__main__":
    ears = Listener()
    question = human("What is the weather in Paris?")

    sound = np.concatenate([pause(1), human("Hey Ultron, what is the weather in Paris?"), pause(3)])
    events = run(ears, sound, "wake", "a")
    heard = ears.finish("wake")
    late = events[-1][1] - (len(sound) / RATE - 3) if events else 0
    check("Wake word and question in one breath", [e for e, _ in events] == ["wake", "end"]
          and heard["text"].lower().startswith("what is the weather in paris"), (events, heard["text"]))
    check("Stops by itself soon after the last word", 0.5 <= late <= 1.5, f"{late:.1f} s")

    sound = np.concatenate([pause(1), human("Hey Ultron."), pause(1.8), question, pause(3)])
    events = run(ears, sound, "wake", "b")
    heard = ears.finish("wake")
    check("Waits when you pause after the wake word", [e for e, _ in events] == ["wake", "end"]
          and "weather" in heard["text"].lower(), (events, heard["text"]))

    events = run(ears, np.concatenate([pause(1), human("Hey Ultron."), pause(8)]), "wake", "c")
    check("Goes back to sleep if no question follows", [e for e, _ in events] == ["wake", "nothing"], events)

    talk = np.concatenate([np.concatenate([human(t), pause(0.6)]) for t in (
        "We could go to the market later and buy some bread.", "Hey, are you coming with us on Sunday?",
        "I read that the electron is very small.", "Hey everyone, the ultra marathon starts at noon.")])
    events = run(ears, talk, "wake", "d")
    check("Ignores ordinary talk", not events, events)

    events = run(ears, np.concatenate([pause(0.5), question, pause(3)]), "command", "e")
    check("Button: stops by itself", [e for e, _ in events] == ["end"]
          and "weather" in ears.finish("button")["text"].lower(), events)
    events = run(ears, pause(8), "command", "f")
    check("Button: gives up on silence", [e for e, _ in events] == ["nothing"], events)

    answer = "The sky appears blue because sunlight is scattered by the gases in the air."
    events = run(ears, np.concatenate([pause(1), human("Stop. What is the capital of Italy?"), pause(3)]), "talking", "g")
    heard = ears.finish("speech", answer)
    check("Interruption is noticed and understood", [e for e, _ in events] == ["speech", "end"]
          and "italy" in heard["text"].lower() and not heard["ignore"], (events, heard["text"]))
    events = run(ears, np.concatenate([pause(0.5), ultron(answer) * 0.5, pause(3)]), "talking", "h")
    heard = ears.finish("speech", answer)
    check("Hears its own voice, and ignores it", heard["ignore"], (events, heard["text"]))
    ears.echoes = 0
    scrap = ultron(answer)[: int(RATE * 0.75)] * 0.5       # Ultron pauses, so its echo stops too
    ignored = []
    for take in ("h1", "h2"):
        run(ears, np.concatenate([pause(0.5), scrap, pause(3)]), "talking", take)
        ignored.append(ears.finish("speech", answer)["ignore"])
    check("Ignores a short scrap of its own voice", all(ignored), ignored)
    check("After two echoes, talking alone no longer interrupts",
          not run(ears, np.concatenate([pause(0.5), ultron(answer) * 0.5]), "talking", "h3"))
    events = run(ears, np.concatenate([pause(1), human("Hey Ultron, what is the capital of Italy?"), pause(3)]), "talking", "h4")
    heard = ears.finish("speech", answer)
    check("But the wake word still does", [e for e, _ in events] == ["speech", "end"]
          and heard["text"].startswith("What is the capital of Italy"), (events, heard["text"]))
    events = run(ears, np.concatenate([pause(1), human("Stop!"), pause(3)]), "talking", "h5")
    heard = ears.finish("speech", answer)
    check("One word is enough: stop", heard["text"].lower().startswith("stop") and not heard["ignore"], (events, heard["text"]))
    knocks = pause(4)
    for at in (0.8, 1.7, 2.9):
        start = int(at * RATE)
        knocks[start:start + 800] = rng.normal(size=800) * np.exp(-np.arange(800) / 120) * 0.6
    check("Knocking does not interrupt", not run(ears, knocks, "talking", "i"))

    splits = [("Hey Ultron, what time is it?", (True, "What time is it?")), ("Hey, Ultron.", (True, "")),
              ("Hey ultra, open it", (True, "Open it")), ("Hey everyone, come here.", (False, "Hey everyone, come here."))]
    check("Separates the wake word from the question", all(split_wake(a) == b for a, b in splits),
          [split_wake(a) for a, b in splits if split_wake(a) != b])
    check("Tells echo from a real word", is_echo("sunlight is scattered by the", answer)
          and not is_echo("Stop", answer) and not is_echo("why is the sea blue then", answer))

    quiet = np.zeros(1600, dtype="<i2").tobytes()
    ears.feed("wake", "z", quiet)
    start = time.perf_counter()
    for _ in range(100):
        ears.feed("wake", "z", quiet)
    used = (time.perf_counter() - start) / 10
    check("Light enough to run all the time", used < 0.25, f"{used:.1%} of one processor core")
    print(f"\n{sum(results)}/{len(results)} passed")
    sys.exit(not all(results))
