"""Ultron's voice: Fish Audio, with the voice model named in .env.

It is the only voice the app uses, in both modes. The text of the answer is sent to Fish
Audio. When Ultron is muted, nothing is sent.
"""
import os
import time
from collections.abc import Iterator
from queue import Empty, Queue
from threading import Event, Thread

import httpx
import numpy as np

from service import web
from service.keys import key
from speech_text import sentences

URL = os.environ.get("FISH_URL", "https://api.fish.audio/v1/tts")
# Two free engines, with the same voice model. On 2026-12-29 the first one hung all day.
# Spell them exactly: Fish Audio bills an unknown name as the paid "s3-pro".
ENGINES = ("s3-pro-free", "s2.1-pro-free")
RATE = 44100
NEXT_TRY = 3            # seconds without sound before another request starts beside the first
TRIES = 3
LONGEST = 30            # then Ultron gives up; normally the sound starts within a second
LEVEL = 0.13            # loudness of the parts with voice
problem = ""            # shown in the app
failed_at = 0.0
working = 0             # the engine that spoke last is asked first


class Failed(Exception):
    pass


class Leveller:
    """Brings the voice to a steady loudness while it is still arriving."""

    def __init__(self) -> None:
        self.energy, self.count, self.gain = 0.0, 0, 1.3

    def __call__(self, x: np.ndarray) -> np.ndarray:
        voiced = x[np.abs(x) > 0.01]
        self.energy += float(np.sum(voiced ** 2))
        self.count += voiced.size
        aim = self.gain
        if self.count > RATE // 4:      # wait for a quarter second of voice before judging
            aim = float(np.clip(LEVEL / np.sqrt(self.energy / self.count), 0.7, 2.2))
        aim = self.gain + (aim - self.gain) * min(1, x.size / RATE)     # change slowly
        y = x * np.linspace(self.gain, aim, x.size)
        self.gain = aim
        over = np.abs(y) > 0.8          # round off peaks, so nothing crackles
        y[over] = np.sign(y[over]) * (0.8 + 0.18 * np.tanh((np.abs(y[over]) - 0.8) / 0.18))
        return y


def ask(client: httpx.Client, engine: str, number: int, spoken: str, news: Queue, over: Event) -> None:
    """One request to Fish Audio. Reports its sound, its end or its failure to `news`."""
    try:
        with client.stream("POST", URL, timeout=web.limit(LONGEST),
                           headers={"Authorization": f"Bearer {key('FISH_API_KEY')}", "model": engine},
                           json={"text": spoken, "reference_id": key("FISH_MODEL_ID"), "format": "pcm", "sample_rate": RATE,
                                 "latency": "balanced", "chunk_length": 100}) as reply:
            if reply.status_code != 200:
                reply.read()
                news.put((number, "failed", reply.status_code, f"status {reply.status_code}: {reply.text[:200]}"))
                return
            for piece in reply.iter_bytes():
                if over.is_set():
                    return
                news.put((number, "sound", piece, ""))
            news.put((number, "end", None, ""))
    except httpx.HTTPError as error:
        news.put((number, "failed", 0, type(error).__name__))
    finally:
        if number:
            client.close()


def stream(text: str) -> Iterator[np.ndarray]:
    """Pieces of sound, 44,100 samples per second, as soon as Fish Audio has made them.

    Fish Audio sometimes hangs. A request that is slow is not dropped, because it may
    still answer. Another one starts beside it, with the other engine, and the first with
    sound is used.
    """
    global problem, failed_at, working
    secret, voice = key("FISH_API_KEY"), key("FISH_MODEL_ID")
    if not secret or not voice:
        problem = "Fish Audio key is missing" if not secret else "Fish Audio model ID is missing"
        raise Failed(problem)
    spoken = " ".join(sentences(text))
    if not spoken:
        return
    news, overs, began = Queue(), [], time.monotonic()
    first, failures, speaker, reason = working, 0, None, "no sound in time"
    level, rest = Leveller(), b""

    def start() -> None:
        overs.append(Event())
        number = len(overs) - 1
        client = web.fresh() if number else web.client      # not the old connection again
        Thread(target=ask, args=(client, ENGINES[(first + number) % 2], number, spoken, news, overs[-1]), daemon=True).start()

    start()
    try:
        while True:
            passed = time.monotonic() - began
            if speaker is None and passed >= LONGEST:
                break
            if speaker is None and len(overs) < TRIES and (passed >= NEXT_TRY * len(overs) or failures == len(overs)):
                start()
            try:
                number, what, value, why = news.get(timeout=LONGEST if speaker is not None else 0.1)
            except Empty:
                if speaker is not None:
                    reason = "the sound stopped"
                    break
                continue
            if what == "failed":
                reason = why
                print(f"Fish Audio try {number + 1} failed: {why}", flush=True)
                failures += 1
                if value and value < 500:       # a wrong key or no credit; asking again would not help
                    problem = {400: "Fish Audio model ID is not accepted", 401: "Fish Audio key is not accepted",
                               402: "Fish Audio needs credit", 403: "Fish Audio key has no speech permission",
                               429: "Fish Audio limit reached"}.get(value, "Fish Audio is not answering")
                    failed_at = time.monotonic()
                    raise Failed(why)
                if number == speaker or (speaker is None and failures == TRIES):
                    break
                continue
            if speaker is None:
                speaker = number
                working = (first + number) % 2
                for other, over in enumerate(overs):
                    if other != number:
                        over.set()
                if number:
                    print(f"Fish Audio was slow, try {number + 1} spoke after {time.monotonic() - began:.1f} s", flush=True)
            if number != speaker:
                continue
            if what == "end":
                problem = ""
                return
            rest += value
            size = len(rest) // 2 * 2
            if size:
                yield level(np.frombuffer(rest[:size], "<i2") / 32768)
                rest = rest[size:]
        problem, failed_at = "Fish Audio is not answering", time.monotonic()
        raise Failed(reason)
    finally:                                    # also when the user stops the answer
        for over in overs:
            over.set()
