"""Trains the "Hey Ultron" detector on this PC. No recording leaves the computer.

Run: .venv\\Scripts\\python.exe 08_enhancements\\train_wake.py          (train and save)
     .venv\\Scripts\\python.exe 08_enhancements\\train_wake.py --test   (measure on unheard voices)
Voices: Piper and the Windows voices, plus your own WAV files if you put any in
storage/my_voice, named yes-me-1.wav (the wake word) or talk-me-1.wav (other speech).
Two voices are first kept out, to test on speakers the network never heard.
"""
import json
import os
import subprocess
import sys
import wave
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from scipy.signal import fftconvolve, resample_poly
from sklearn.neural_network import MLPClassifier

from wake import FRAMES, IN_A_ROW, THRESHOLD, TRAINED, Network, features

ROOT = Path(__file__).resolve().parent.parent
CLIPS = ROOT / "storage" / "wake_voices"
MINE = ROOT / "storage" / "my_voice"
RATE = 16000
HELD_OUT = ("zira", "paul")

YES = ["Hey Ultron", "Hey Ultron.", "Hey Ultron!", "Hey, Ultron.", "Hey Ultron?"]
CLOSE = [  # sounds similar, must not wake it
    "Hey Siri.", "Hey Google.", "Hey Tron.", "Hey Elton.", "Hey Ulrich.", "Hey Alton.", "Hey all.",
    "Hey Ultra.", "Hey neutron.", "Hey, all of them.", "Hey Aaron.", "Hello Ultra.", "Electron.",
    "Neutron.", "Ultra strong.", "A bull ran.", "Hey, you all run.", "Hey there.", "Say all wrong.",
    "Hey, what's wrong?", "Ultrasound.", "They all run.", "Hey, hold on.", "Alexa.", "Hey Patron.",
]
TALK = [
    "The weather is nice today, so we could go for a walk by the river.",
    "Can you pass me the salt and the pepper, please?",
    "I think the meeting starts at ten, but I am not completely sure.",
    "She bought three books and a small lamp for her desk.",
    "What time does the train to the airport leave tomorrow morning?",
    "He said that the results were ultimately much better than last year.",
    "Turn the music down a little, I am trying to read.",
    "We watched a long film about robots, and then everybody went home.",
    "Hey, did you finish the report that I asked you for on Monday?",
    "The electron and the neutron are parts of an atom.",
    "Hey everyone, welcome back to the show, today we talk about cooking.",
    "My brother runs a small shop near the old station.",
]
FRENCH = [
    "Bonjour, est-ce que tu peux fermer la porte s'il te plaît ?",
    "Hé, attends-moi, j'arrive dans deux minutes.",
    "Le train est encore en retard, on va rater le début du film.",
    "Et alors, qu'est-ce qu'on mange ce soir ?",
    "L'électron tourne autour du noyau de l'atome.",
    "Il faut acheter du pain, du lait et des pommes au marché.",
    "Eh, les autres sont déjà partis à la maison.",
    "Je ne trouve plus mes clés, tu les as vues quelque part ?",
]


def make_clips() -> None:
    CLIPS.mkdir(parents=True, exist_ok=True)
    if any(CLIPS.iterdir()):
        return
    phrases = []
    for text in YES:
        for rate in ("-20%", "0%", "+25%"):
            for pitch in ("-15%", "0%", "+15%"):
                phrases.append({"kind": "yes", "text": text, "rate": rate, "pitch": pitch})
    for text in CLOSE:
        for rate, pitch in (("0%", "0%"), ("+15%", "+10%"), ("-15%", "-10%")):
            phrases.append({"kind": "no", "text": text, "rate": rate, "pitch": pitch})
    phrases += [{"kind": "talk", "text": t, "rate": "0%", "pitch": "0%"} for t in TALK]
    phrases += [{"kind": "talk", "text": t, "rate": "0%", "pitch": "0%", "language": "fr"} for t in FRENCH]
    listing = CLIPS.parent / "wake_phrases.json"
    listing.write_text(json.dumps(phrases, ensure_ascii=False), "utf-8")
    subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                    str(Path(__file__).parent / "make_voices.ps1"), "-Out", str(CLIPS),
                    "-PhraseFile", str(listing)], check=True)
    listing.unlink()

    from piper_tts import PiperVoice, SynthesisConfig
    piper = PiperVoice.load(str(ROOT / "models" / "piper" / "en_US-ryan-high.onnx"))
    for i, p in enumerate(p for p in phrases if "language" not in p):
        if p["pitch"] != "0%" and p["kind"] == "yes":
            continue  # pitch is changed later; Piper has no pitch setting
        speed = {"-20%": 1.25, "+25%": 0.8, "+15%": 0.87, "-15%": 1.15}.get(p["rate"], 1.0)
        for take in range(4 if p["kind"] == "yes" else 1):
            config = SynthesisConfig(length_scale=speed, noise_scale=0.5 + 0.2 * take)
            sound = np.concatenate([c.audio_int16_array for c in piper.synthesize(p["text"], config)])
            with wave.open(str(CLIPS / f"{p['kind']}-ryan-{i}x{take}.wav"), "wb") as f:
                f.setparams((1, 2, 22050, 0, "NONE", ""))
                f.writeframes(sound.astype("<i2").tobytes())


def load(path: Path) -> np.ndarray:
    """A clip at 16,000 Hz from -1 to 1, without the silence around it."""
    with wave.open(str(path)) as f:
        rate = f.getframerate()
        x = np.frombuffer(f.readframes(f.getnframes()), "<i2").astype(np.float32) / 32768
        x = x[:: f.getnchannels()]
    divide = np.gcd(rate, RATE)
    x = resample_poly(x, RATE // divide, rate // divide)
    loud = np.flatnonzero(np.abs(x) > 0.02 * np.abs(x).max())
    return x[loud[0]:loud[-1] + 1]


def vary(x: np.ndarray, rng) -> np.ndarray:
    """Another speaker, room and microphone, more or less."""
    x = resample_poly(x, int(rng.integers(82, 119)), 100)          # pitch and speed together
    if rng.random() < 0.5:                                          # a room
        length = int(RATE * rng.uniform(0.08, 0.35))
        echo = rng.normal(size=length) * np.exp(-np.arange(length) / length * 6) * rng.uniform(0.02, 0.10)
        echo[0] = 1
        x = fftconvolve(x, echo)
    if rng.random() < 0.4:                                          # a cheap microphone
        x = np.convolve(x, [0.25, 0.5, 0.25] if rng.random() < 0.5 else [1, -0.6], "same")
    return x / (np.abs(x).max() + 1e-6)


def noise(length: int, rng) -> np.ndarray:
    x = rng.normal(size=length + 1)
    if rng.random() < 0.6:                                          # deeper, like a fan
        x = np.convolve(x, np.ones(int(rng.integers(4, 40))), "same")
    if rng.random() < 0.3:
        x += np.sin(np.arange(length + 1) * 2 * np.pi * rng.uniform(50, 900) / RATE) * x.std()
    x = np.diff(x) if rng.random() < 0.2 else x[:length]
    return x / (x.std() + 1e-6)


def scene(job) -> tuple[np.ndarray, np.ndarray]:
    """One mixed recording, turned into windows with labels."""
    wanted, clip, other, seed = job
    rng = np.random.default_rng(seed)
    speech = vary(load(clip), rng)
    before = int(RATE * rng.uniform(2.0, 2.6))
    total = before + len(speech) + int(RATE * 0.9)
    sound = np.zeros(total)
    sound[before:before + len(speech)] = speech
    if wanted and other and rng.random() < 0.6:                    # talk before, or a command right after
        extra = vary(load(other), rng) * rng.uniform(0.4, 1)
        if rng.random() < 0.5:
            start = before + len(speech) + int(RATE * rng.uniform(0.02, 0.3))
            piece = extra[: max(0, total - start)]
            sound[start:start + len(piece)] += piece
        else:
            stop = before - int(RATE * rng.uniform(0.15, 0.6))
            piece = extra[-stop:]
            sound[stop - len(piece):stop] += piece
    volume = 10 ** rng.uniform(-1.7, -0.1)
    sound = sound * volume + noise(total, rng) * volume * 0.12 * 10 ** (-rng.uniform(4, 34) / 20)
    pcm = (np.clip(sound, -1, 1) * 32767).astype(np.int16)
    frames = scene.features._get_embeddings(pcm)
    ends = (np.arange(len(frames)) * 8 + 76) * 160                 # last sample each embedding has heard
    at = np.arange(FRAMES, len(frames) + 1)
    windows = np.stack([frames[i - FRAMES:i] for i in at])
    end = ends[at - 1] - (before + len(speech))
    if not wanted:
        return windows[::2], np.zeros(len(windows[::2]))
    good = (end >= -0.04 * RATE) & (end <= 0.32 * RATE)
    early = end < -0.35 * RATE                                       # only "Hey", or not even that
    keep = good | early
    keep &= good | (rng.random(len(keep)) < 0.4)
    return windows[keep], good[keep].astype(float)


def start_worker() -> None:
    scene.features = features()


def jobs(clips: list[Path], times: dict[str, int], seed: int) -> list:
    rng = np.random.default_rng(seed)
    talk = [c for c in clips if c.name.startswith("talk")]
    out = []
    for clip in clips:
        kind = clip.name.split("-")[0]
        for _ in range(times[kind]):
            other = talk[rng.integers(len(talk))] if talk else None
            out.append((kind == "yes", clip, other, int(rng.integers(2**31))))
    return out


def build(pool, work) -> tuple[np.ndarray, np.ndarray]:
    parts = list(pool.map(scene, work, chunksize=16))
    return np.concatenate([p[0] for p in parts]).astype(np.float32), np.concatenate([p[1] for p in parts])


def quiet_windows(seed: int) -> np.ndarray:
    """Noise without speech."""
    rng, made, tool = np.random.default_rng(seed), [], features()
    for _ in range(60):
        pcm = np.clip(noise(RATE * 5, rng) * 10 ** rng.uniform(0, 3.6), -32768, 32767).astype(np.int16)
        frames = tool._get_embeddings(pcm)
        made += [frames[i - FRAMES:i] for i in range(FRAMES, len(frames) + 1, 3)]
    return np.stack(made).astype(np.float32)


def fit(x: np.ndarray, y: np.ndarray, target: Path) -> None:
    flat = x.reshape(len(x), -1)
    mean, spread = flat.mean(0), flat.std(0) + 1e-3
    model = MLPClassifier((96, 32), alpha=3e-3, batch_size=512, max_iter=22, early_stopping=True,
                          n_iter_no_change=5, random_state=1)
    # Show the wake word as often as everything else.
    yes, no = np.flatnonzero(y == 1), np.flatnonzero(y == 0)
    pick = np.concatenate([no, np.random.default_rng(1).choice(yes, len(no) // 2)])
    model.fit((flat[pick] - mean) / spread, y[pick])
    arrays = {f"w{i}": w.astype(np.float32) for i, w in enumerate(model.coefs_)}
    arrays |= {f"b{i}": b.astype(np.float32) for i, b in enumerate(model.intercepts_)}
    np.savez_compressed(target, mean=mean, spread=spread, **arrays)


def every_window(job) -> tuple[bool, str, np.ndarray]:
    """Like scene(), but all windows in order, as in real use."""
    wanted, clip, _, seed = job
    rng = np.random.default_rng(seed)
    speech = vary(load(clip), rng)
    sound = np.concatenate([np.zeros(RATE * 2), speech, np.zeros(RATE)])
    volume = 10 ** rng.uniform(-1.3, -0.1)
    sound = sound * volume + noise(len(sound), rng) * volume * 0.12 * 10 ** (-rng.uniform(8, 30) / 20)
    frames = scene.features._get_embeddings((np.clip(sound, -1, 1) * 32767).astype(np.int16))
    return wanted, clip.name.split("-")[0], np.stack([frames[i - FRAMES:i] for i in range(FRAMES, len(frames) + 1)]).astype(np.float32)


def report(network: Network, tests: list, name: str) -> None:
    print(name)
    said = {"yes": "heard when said", "no": "woke on similar words", "talk": "woke on normal talk"}
    scores = [(kind, network(windows)) for _, kind, windows in tests]
    for limit in (0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8):
        line = []
        for kind, label in said.items():
            group = [s for k, s in scores if k == kind]
            woke = sum(any((s[i:i + IN_A_ROW] >= limit).all() for i in range(len(s) - IN_A_ROW + 1)) for s in group)
            line.append(f"{label} {woke}/{len(group)}")
        print(f"  sensitivity limit {limit}{' (used)' if limit == THRESHOLD else ''}: " + ", ".join(line), flush=True)


def prepared(pool, name: str, clips: list[Path], times: dict[str, int], seed: int):
    """Windows for one group of voices, kept on disk so later training is quick."""
    saved = CLIPS.parent / f"wake_{name}.npz"
    if not saved.exists():
        x, y = build(pool, jobs(clips, times, seed))
        np.savez(saved, x=x.astype(np.float16), y=y)
    with np.load(saved) as data:
        return data["x"].astype(np.float32), data["y"]


if __name__ == "__main__":
    os.environ.update(OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1")  # for the workers
    make_clips()
    clips = sorted(CLIPS.glob("*.wav"))
    known = [c for c in clips if c.name.split("-")[1] not in HELD_OUT]
    unknown = [c for c in clips if c.name.split("-")[1] in HELD_OUT]
    mine = sorted(MINE.glob("*.wav")) if MINE.exists() else []
    print(f"{len(clips)} clips, plus {len(mine)} of your own", flush=True)
    times = {"yes": 14, "no": 5, "talk": 14}
    with ProcessPoolExecutor(8, initializer=start_worker) as pool:
        x, y = prepared(pool, "known", known, times, 1)
        quiet = quiet_windows(2)
        x, y = np.concatenate([x, quiet]), np.concatenate([y, np.zeros(len(quiet))])
        if "--test" in sys.argv:
            trial = CLIPS.parent / "trial.npz"
            fit(x, y, trial)
            tests = list(pool.map(every_window, jobs(unknown, {"yes": 3, "no": 2, "talk": 4}, 99), chunksize=8))
            report(Network(trial), tests, f"Voices it never heard ({', '.join(HELD_OUT)})")
            trial.unlink()
            sys.exit(0)
        more = [prepared(pool, "unknown", unknown, times, 3)]
        if mine:  # your voice counts more than the artificial ones
            more.append(build(pool, jobs(mine, {"yes": 80, "no": 40, "talk": 40}, 4)))
    fit(np.concatenate([x] + [m[0] for m in more]), np.concatenate([y] + [m[1] for m in more]), TRAINED)
    print("saved", TRAINED.name)
