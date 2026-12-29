"""Opens Ultron when you say "Hey Ultron" while it is closed.

A small program without a window. It uses the microphone only while Ultron is closed. The last
three seconds of sound stay in memory, and nothing is saved or sent. When the small network hears
the wake word, Whisper checks the words before anything opens.

  wake_on.cmd   starts it, and can start it with Windows
  wake_off.cmd  stops it, and removes it from the Windows start
"""
import ctypes
import os
import queue
import socket
import subprocess
import sys
import threading
import time
import winreg
from collections import deque
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "02_speech_to_text"), str(ROOT / "05_text_to_speech")]

RATE = 16000
STEP = 1280                      # 80 ms, the piece the wake word network wants
KEEP = 3.0                       # seconds given to Whisper
VOICE = 0.3                      # at least this many seconds of a human voice
ALMOST = 0.2                     # scores from here on are noted in the log, to see why it stayed closed
AFTER = 0.7                      # a little more sound, so the word is complete
STARTING = 150                   # seconds Ultron may need to open
PORT = 8767                      # makes sure that only one runs, and receives "stop"
APP = "local.ultron.assistant-sim"               # Ultron's own mark that it is open
RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
NAME = "Ultron wake word"
LOG = ROOT / "storage" / "logs" / "waker.log"
HELLO = ROOT / "storage" / "waking.npy"          # "I am waking up.", made once by Fish Audio
HIDDEN = subprocess.CREATE_NO_WINDOW
over = threading.Event()


def log(text: str) -> None:
    LOG.parent.mkdir(parents=True, exist_ok=True)
    if LOG.exists() and LOG.stat().st_size > 200_000:
        LOG.unlink()
    with LOG.open("a", encoding="utf-8") as file:
        file.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {text}\n")


def is_open() -> bool:
    """Is the Ultron window or its mini orb running?"""
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenMutexW.restype = ctypes.c_void_p
    mark = kernel.OpenMutexW(0x00100000, False, APP)
    if mark:
        kernel.CloseHandle(ctypes.c_void_p(mark))
    return bool(mark) or ctypes.get_last_error() == 5     # 5: it exists, but belongs to an administrator


def microphone():
    """Pieces of sound, until Ultron opens or this program ends."""
    import sounddevice as sd

    sd._terminate()              # look again which microphones exist
    sd._initialize()
    pieces: queue.Queue = queue.Queue(maxsize=100)

    def take(data, *_):
        try:
            pieces.put_nowait(np.frombuffer(bytes(data), dtype="<i2"))
        except queue.Full:
            pass

    with sd.RawInputStream(samplerate=RATE, channels=1, dtype="int16", blocksize=STEP, callback=take):
        count = 0
        while not over.is_set():
            yield pieces.get(timeout=5)          # queue.Empty: the microphone was removed
            count += 1
            if count % 12 == 0 and is_open():    # about once a second
                return


def heard(pieces, word) -> np.ndarray | None:
    """Wait for the wake word. Returns the sound around it, or None if the sound ended."""
    recent: deque = deque(maxlen=int(KEEP * RATE / STEP))
    word.reset()
    best = calm = 0
    for piece in pieces:
        recent.append(piece)
        called = word.feed(piece)
        best, calm = max(best, word.score), 0 if word.score >= ALMOST else calm + 1
        if calm == 12:           # a second later
            if best >= ALMOST:
                log(f"Almost: the network was {best:.0%} sure.")
            best = 0
        if called:
            for _ in range(int(AFTER * RATE / STEP)):
                if (more := next(pieces, None)) is not None:
                    recent.append(more)
            return np.concatenate(recent)
    return None


def is_name(sound: np.ndarray) -> bool:
    """Whisper checks the words in its own process, so its memory is free again afterwards."""
    python = Path(sys.executable).with_name("python.exe")
    done = subprocess.run([python, __file__, "check"], input=sound.astype("<i2").tobytes(),
                          capture_output=True, timeout=60, creationflags=HIDDEN)
    if done.returncode:
        log("The check failed: " + done.stderr.decode("utf-8", "replace").strip().splitlines()[-1][:200])
    answer = done.stdout.decode().strip()
    if answer != "yes":
        log(f"Stayed closed: {answer or 'no answer'}.")
    return answer == "yes"


def write(sound: np.ndarray) -> str:
    """Whisper without the hint "Ultron" that stt.py gives it."""
    import stt
    from faster_whisper.audio import pad_or_trim
    from faster_whisper.tokenizer import Tokenizer

    model = stt.get_model()
    parts = model.feature_extractor(sound)
    parts = pad_or_trim(parts, min(3000, parts.shape[-1] + 100))
    words = Tokenizer(model.hf_tokenizer, model.model.is_multilingual, task="transcribe", language="en")
    result = model.model.generate(model.encode(parts), [model.get_prompt(words, [], without_timestamps=True)],
                                  beam_size=5, max_length=60, no_repeat_ngram_size=4)[0]
    return words.decode([t for t in result.sequences_ids[0] if t < words.eot])


def judge(sound: np.ndarray) -> str:
    """"yes" if a person speaks and Whisper reads the name, with or without the hint. Else the reason.

    The voice comes first: with the hint, Whisper writes "Ultron" even for a fan or for silence.
    """
    import stt
    from faster_whisper.vad import VadOptions, get_speech_timestamps
    from wake_name import is_called

    sound = sound.astype(np.float32) / 32768
    voice = get_speech_timestamps(sound, VadOptions(min_speech_duration_ms=200, speech_pad_ms=0))
    if sum(part["end"] - part["start"] for part in voice) < VOICE * RATE:
        return "no human voice"
    if is_called(write(sound)) or is_called(stt.live(sound), hinted=True):
        return "yes"
    return "a voice, but the words were not the name"


def named(sound: np.ndarray) -> bool:
    return judge(sound) == "yes"


def check() -> None:
    print(judge(np.frombuffer(sys.stdin.buffer.read(), dtype="<i2")))


def make_hello() -> None:
    if HELLO.exists():
        return
    try:
        import fish
        np.save(HELLO, np.concatenate(list(fish.stream("I am waking up."))).astype(np.float32))
    except Exception:            # without internet or a key, a tone is played
        log("The greeting could not be made yet.")


def say_hello() -> None:
    try:
        import sounddevice as sd
        if HELLO.exists():
            sd.play(np.load(HELLO), 44100)
        else:
            t = np.arange(int(0.5 * 44100)) / 44100
            sd.play((0.2 * np.sin(2 * np.pi * (110 + 110 * t) * t) * np.hanning(t.size)).astype(np.float32), 44100)
        sd.wait()
    except Exception as why:
        log(f"No sound: {type(why).__name__}")


def open_ultron() -> bool:
    small = subprocess.STARTUPINFO(dwFlags=subprocess.STARTF_USESHOWWINDOW, wShowWindow=7)   # minimized
    subprocess.Popen(["cmd", "/c", str(ROOT / "start_ultron.cmd")], cwd=ROOT, startupinfo=small,
                     creationflags=subprocess.CREATE_NEW_CONSOLE)
    say_hello()
    for _ in range(STARTING):
        if over.wait(1) or is_open():
            return True
    return False


def wait_for_name() -> None:
    from wake import WakeWord

    word = WakeWord()
    log("Listening")
    while not over.is_set():
        if is_open():
            over.wait(3)
            continue
        try:
            pieces = microphone()
            sound = heard(pieces, word)
            pieces.close()       # the microphone is free from here on
            if sound is None:
                continue
            if not is_name(sound):
                continue
            log("Heard the wake word. Opening Ultron.")
            threading.Thread(target=make_hello, daemon=True).start()
            log("Ultron is open." if open_ultron() else "Ultron did not open. The reason is in storage\\logs.")
        except Exception as why:
            log(f"Trying again in 10 seconds: {type(why).__name__} {why}"[:200])
            over.wait(10)


def tell(message: bytes) -> bool:
    """Speak to the copy that is running. False if there is none."""
    try:
        with socket.create_connection(("127.0.0.1", PORT), 2) as line:
            line.sendall(message)
            return line.recv(16) == b"ultron waker"
    except OSError:
        return False


def wait_for_stop(door: socket.socket) -> None:
    while not over.is_set():
        line, _ = door.accept()
        with line:
            try:
                line.settimeout(2)
                message = line.recv(16)
                line.sendall(b"ultron waker")
            except OSError:
                continue
        if message == b"stop":
            over.set()


def run() -> None:
    door = socket.socket()
    try:
        door.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        door.bind(("127.0.0.1", PORT))
    except OSError:
        return                   # it already runs
    door.listen()
    ctypes.windll.kernel32.SetPriorityClass(ctypes.c_void_p(-1), 0x00004000)     # give way to games and other programs
    threading.Thread(target=wait_for_stop, args=(door,), daemon=True).start()
    threading.Thread(target=make_hello, daemon=True).start()
    wait_for_name()
    log("Stopped")
    os._exit(0)


def with_windows(on: bool) -> None:
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN) as key:
        if on:
            python = Path(sys.executable).with_name("pythonw.exe")
            winreg.SetValueEx(key, NAME, 0, winreg.REG_SZ, f'"{python}" "{Path(__file__).resolve()}"')
        else:
            try:
                winreg.DeleteValue(key, NAME)
            except FileNotFoundError:
                pass


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "run"
    if what == "check":
        check()
    elif what == "status":
        print("Ultron is listening for its name." if tell(b"hello") else "Ultron is not listening for its name.")
    elif what == "stop":
        print("Stopped." if tell(b"stop") else "It was not running.")
    elif what in ("startup-on", "startup-off"):
        with_windows(what == "startup-on")
    else:
        run()
