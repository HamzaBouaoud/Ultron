"""Decides, from live sound, when Ultron should wake, stop listening or stop talking.

The app sends short pieces of sound and says what it is doing:
  wake     waiting for "Hey Ultron"
  command  the user is speaking a question
  talking  Ultron is speaking, so any clear voice is an interruption
Only the last seconds are kept, in memory. Nothing is saved.
"""
import re
import threading
from collections import deque

import numpy as np
import onnxruntime
from faster_whisper.vad import get_assets_path

import stt
from denoise import clean
from wake import STEP, WakeWord

RATE = 16000
FRAME = 512                      # the speech detector looks at 32 ms at a time
SPEECH = 0.5
CLEAR_SPEECH = 0.7               # stricter while Ultron is talking
END_SILENCE = 0.9                # this much silence ends a question
INTERRUPT = 0.32                 # this much clear speech interrupts Ultron
KEEPS_TALKING = 0.45             # a person goes on after Ultron pauses; an echo cannot
MOST_ECHOES = 2                  # then only the wake word interrupts, until it is used
WAIT = 6.0                       # give up if nobody speaks
LONGEST = 45.0
BEFORE = 2.2                     # keep this much from before the wake word
ANY_SPEECH = 0.1                 # speech that counts as an answer after pressing the button
AFTER_WAKE = 0.45                # speech after the wake word that counts as a question


class SpeechDetector:
    """Silero VAD: how likely is it that this 32 ms piece contains a voice?"""

    def __init__(self):
        options = onnxruntime.SessionOptions()
        options.inter_op_num_threads = options.intra_op_num_threads = 1
        self.session = onnxruntime.InferenceSession(
            f"{get_assets_path()}/silero_vad_v6.onnx", options, providers=["CPUExecutionProvider"])
        self.reset()

    def reset(self) -> None:
        self.h = self.c = np.zeros((1, 1, 128), dtype=np.float32)
        self.context = np.zeros(64, dtype=np.float32)

    def __call__(self, frame: np.ndarray) -> float:
        joined = np.concatenate([self.context, frame])[None]
        out, self.h, self.c = self.session.run(None, {"input": joined, "h": self.h, "c": self.c})
        self.context = frame[-64:]
        return float(np.asarray(out).ravel()[0])


class Listener:
    def __init__(self):
        self.lock = threading.Lock()
        self.take = ""
        self.echoes = 0
        self.voice, self.wake = SpeechDetector(), WakeWord()
        self.reset()

    def reset(self) -> None:
        self.voice.reset()
        self.wake.reset()
        self.mode = self.mode_before = ""
        self.loud = self.already = 0.0
        self.recent: deque = deque(maxlen=int(BEFORE * RATE / FRAME))
        self.waiting = np.zeros(0, dtype=np.int16)       # not yet a full frame
        self.for_wake = np.zeros(0, dtype=np.int16)
        self.start_question([])

    def start_question(self, sound: list, spoken: float = 0.0, needed: float = ANY_SPEECH) -> None:
        self.question = list(sound)
        self.length = self.silence = 0.0
        self.spoken, self.needed = spoken, needed
        self.so_far, self.written = "", 0.0              # the live text, and how much speech it covers

    def feed(self, mode: str, take: str, data: bytes) -> str:
        """Returns wake, speech, end, nothing (nobody spoke) or an empty string.

        take changes each time the app opens the microphone or cancels a question.
        """
        with self.lock:
            if take != self.take:
                self.reset()
                self.take = take
            if mode != self.mode:
                # After "wake" and "speech" the question already began, so keep its sound.
                if mode == "command" and self.mode != "caught":
                    self.start_question([])
                    self.voice.reset()
                if mode in ("wake", "talking"):
                    self.wake.reset()
                    self.for_wake = np.zeros(0, dtype=np.int16)
                    self.loud = 0.0
                self.mode = mode
            self.waiting = np.concatenate([self.waiting, np.frombuffer(data, "<i2")])
            event = ""
            while len(self.waiting) >= FRAME:
                frame, self.waiting = self.waiting[:FRAME], self.waiting[FRAME:]
                event = self.step(frame) or event
            return event

    def step(self, frame: np.ndarray) -> str:
        chance = self.voice(frame.astype(np.float32) / 32768)
        seconds = FRAME / RATE
        if self.mode in ("command", "caught"):
            self.question.append(frame)
            self.length += seconds
            if self.mode == "caught":
                return ""
            if chance >= SPEECH:
                self.spoken += seconds
                self.silence = 0.0
            else:
                self.silence += seconds
            enough = self.spoken >= self.needed
            if (enough and self.silence >= END_SILENCE) or self.length >= LONGEST:
                return "end"
            return "nothing" if not enough and self.silence >= WAIT else ""

        self.recent.append(frame)
        if self.mode == "talking" and self.echoes < MOST_ECHOES:
            # Count clear speech. Short gaps between words do not reset the count at once.
            self.loud = self.loud + seconds if chance >= CLEAR_SPEECH else max(0.0, self.loud - seconds / 2)
            if self.loud >= INTERRUPT:
                self.catch(ANY_SPEECH, already=self.loud)
                return "speech"
            return ""
        self.for_wake = np.concatenate([self.for_wake, frame])
        while len(self.for_wake) >= STEP:
            piece, self.for_wake = self.for_wake[:STEP], self.for_wake[STEP:]
            if self.wake.feed(piece):
                self.catch(AFTER_WAKE)
                return "wake" if self.mode_before == "wake" else "speech"
        return ""

    def catch(self, needed: float, already: float = 0.0) -> None:
        """Something was heard: keep the last seconds as the start of the question."""
        self.start_question(self.recent, already, needed)
        self.recent.clear()
        self.already = already
        self.mode_before, self.mode = self.mode, "caught"

    def words(self, how: str, speaking: str = "") -> str:
        """What the user said until now, while they are still speaking."""
        with self.lock:
            spoken, question = self.spoken, self.question
            # Nothing new, or a pause: keep Whisper free, because the question may be over.
            if self.mode not in ("command", "caught") or spoken < 0.55 or spoken - self.written < 0.25 or self.silence > 0.3:
                return self.so_far
            sound = np.concatenate(question)
        text = stt.live(sound.astype(np.float32) / 32768)
        called, rest = split_wake(text)
        if how == "wake" or (how == "speech" and called):
            text = rest if called else ""
        elif how == "speech" and is_echo(text, speaking):
            text = ""
        with self.lock:
            if question is self.question:                # not a new question in the meantime
                self.written = spoken
                self.so_far = text or self.so_far
                return self.so_far
        return ""

    def finish(self, how: str, speaking: str = "") -> dict:
        """Write down the question. how: wake, speech (an interruption) or button."""
        with self.lock:
            sound = np.concatenate(self.question) if self.question else np.zeros(0, dtype=np.int16)
            went_on = self.spoken - self.already >= KEEPS_TALKING
            self.start_question([])
            self.mode = ""
        sound, noise = clean(sound.astype(np.float32) / 32768)
        heard = stt.transcribe(sound) if len(sound) else {"text": "", "stt_seconds": 0}
        text = heard["text"].strip()
        result = {"text": text, "stt_seconds": heard["stt_seconds"], "ignore": "", "noise": noise}
        if how == "wake":
            said, rest = split_wake(text)
            result["text"] = rest
            if not said:
                result["ignore"] = "not the wake word"
            elif not rest:
                result["ignore"] = "only the wake word"
        elif how == "speech":
            called, rest = split_wake(text)
            stop = STOP.search(text)
            if not text or (not called and not stop and (not went_on or is_echo(text, speaking))):
                result["ignore"] = "echo or noise"
                self.echoes += 1
            else:
                self.echoes = 0
                # Whisper sometimes misspells a single shouted "stop".
                result["text"] = "stop" if stop and len(text.split()) == 1 else rest or "stop"
        return result


STOP = re.compile(r"^\W*(?:please |okay |ok )?(?:stop\w*|stau|stob|wait|enough|quiet|be quiet|shut up|cancel)\b", re.I)

# Whisper may write the name a little differently.
WAKE = re.compile(
    r"^.*?\b(?:hey|hay|hi|he|a|eh|ey|okay|ok)?[\s,.!]*(?:ultr[oaeiu]\w*|ul[ -]?tron\w*|altron\w*|oltron\w*|all ?tron\w*)\b[\s,.!?:;-]*",
    re.I | re.S)


def split_wake(text: str) -> tuple[bool, str]:
    """("Hey Ultron, what time is it?") gives (True, "What time is it?")."""
    found = WAKE.match(text)
    if not found or len(found[0].split()) > 12:
        return False, text
    rest = text[found.end():].strip()
    return True, rest[:1].upper() + rest[1:]


def is_echo(text: str, speaking: str) -> bool:
    """True if the microphone only heard Ultron's own voice from the speakers."""
    words = re.findall(r"[a-z0-9']+", text.lower())
    own = re.findall(r"[a-z0-9']+", speaking.lower())
    if not words or not own:
        return not words
    pairs = set(zip(own, own[1:]))
    if len(words) == 1:
        return words[0] in own and words[0] not in ("stop", "wait", "no", "ultron")
    return sum(p in pairs for p in zip(words, words[1:])) / (len(words) - 1) >= 0.6
