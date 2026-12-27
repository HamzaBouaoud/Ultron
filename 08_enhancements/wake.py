"""Hears "Hey Ultron". Google's speech embedding model (from openWakeWord) turns
sound into numbers, and a small network trained here decides if they match."""
from pathlib import Path

import numpy as np
from openwakeword.utils import AudioFeatures

HERE = Path(__file__).resolve().parent
MODELS = HERE.parent / "models" / "wakeword"
TRAINED = HERE / "hey_ultron.npz"
FRAMES = 16          # embeddings per decision: about 2 seconds of sound
STEP = 1280          # samples between decisions: 80 ms at 16,000 Hz
THRESHOLD = 0.6
IN_A_ROW = 2         # one lucky frame is not enough


def features() -> AudioFeatures:
    return AudioFeatures(str(MODELS / "melspectrogram.onnx"), str(MODELS / "embedding_model.onnx"),
                         inference_framework="onnx")


class Network:
    """The trained network, run with plain NumPy."""

    def __init__(self, path: Path = TRAINED):
        with np.load(path) as saved:
            self.mean, self.spread = saved["mean"], saved["spread"]
            count = len([k for k in saved.files if k.startswith("w")])
            self.layers = [(saved[f"w{i}"], saved[f"b{i}"]) for i in range(count)]

    def __call__(self, windows: np.ndarray) -> np.ndarray:
        x = (windows.reshape(len(windows), -1) - self.mean) / self.spread
        for i, (weights, bias) in enumerate(self.layers):
            x = x @ weights + bias
            x = np.maximum(x, 0) if i < len(self.layers) - 1 else 1 / (1 + np.exp(-x))
        return x[:, 0]


class WakeWord:
    def __init__(self):
        self.features, self.network = features(), Network()
        self.reset()

    def reset(self) -> None:
        self.features.reset()
        self.features.feature_buffer = np.zeros((FRAMES, 96), dtype=np.float32)
        self.hits = 0
        self.score = 0.0

    def feed(self, samples: np.ndarray) -> bool:
        """Take the next 1,280 samples (16-bit). True when the wake word was just said."""
        self.features(samples)
        recent = self.features.get_features(FRAMES)
        self.score = float(self.network(np.asarray(recent, dtype=np.float32))[0])
        self.hits = self.hits + 1 if self.score >= THRESHOLD else 0
        return self.hits == IN_A_ROW
