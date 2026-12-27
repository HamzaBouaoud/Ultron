"""Removes steady background noise, such as a fan or an engine, before Whisper listens.

It keeps a running estimate of how loud each pitch is when nobody speaks, and turns down
every pitch that is not clearly louder than that.
"""
import numpy as np

RATE = 16000
SIZE = 512                  # 32 ms
HOP = SIZE // 2
WINDOW = np.sqrt(np.hanning(SIZE + 1)[:SIZE])
QUIETEST = 0.12             # never remove everything: full silence sounds unnatural to Whisper
MEMORY = 94                 # frames (1.5 s) in which the quietest moment counts as noise


class Denoiser:
    def __init__(self) -> None:
        self.before = np.zeros(HOP)
        self.tail = np.zeros(HOP)
        self.smooth = None
        self.lowest: list = []
        self.gain = np.ones(HOP + 1)
        self.clean = np.zeros(HOP + 1)

    def __call__(self, frame: np.ndarray) -> np.ndarray:
        """Any multiple of 256 samples in, the same number out, 16 ms later."""
        return np.concatenate([self.step(frame[i:i + HOP]) for i in range(0, len(frame), HOP)]).astype(np.float32)

    def step(self, new: np.ndarray) -> np.ndarray:
        spectrum = np.fft.rfft(np.concatenate([self.before, new]) * WINDOW)
        self.before = new
        power = np.abs(spectrum) ** 2 + 1e-10
        self.smooth = power if self.smooth is None else 0.8 * self.smooth + 0.2 * power
        self.lowest = [*self.lowest[-MEMORY + 1:], self.smooth]
        noise = np.min(self.lowest, axis=0) * 2.0       # the minimum is below the average
        now = power / noise
        # Mix with the last frame, so that the gain does not flicker ("musical noise").
        ratio = 0.94 * self.clean / noise + 0.06 * np.maximum(now - 1, 0)
        self.gain = np.maximum(ratio / (1 + ratio), QUIETEST)
        self.clean = self.gain ** 2 * power
        sound = np.fft.irfft(spectrum * self.gain) * WINDOW
        out = sound[:HOP] + self.tail
        self.tail = sound[HOP:]
        return out


def noisy(sound: np.ndarray) -> bool:
    """True if the quiet moments are less than 15 dB below the voice."""
    frames = sound[:len(sound) // SIZE * SIZE].reshape(-1, SIZE)
    if len(frames) < 10:
        return False
    loudness = np.sqrt(np.mean(frames ** 2, axis=1))
    quiet, voice = np.percentile(loudness, (10, 95))
    return quiet > 0.001 and voice < quiet * 5.6


def clean(sound: np.ndarray) -> tuple[np.ndarray, bool]:
    """A whole recording. Clean ones are returned unchanged, because filtering costs detail."""
    if not noisy(sound):
        return sound, False
    denoiser = Denoiser()
    whole = np.concatenate([sound, np.zeros(-len(sound) % HOP)])
    denoiser(whole[:3 * RATE // HOP * HOP])      # learn the noise first, then start again
    denoiser.before = denoiser.tail = np.zeros(HOP)
    return denoiser(whole), True
