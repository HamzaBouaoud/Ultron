"""Speech to text with a local Whisper model."""
import io
import time
from functools import lru_cache
from pathlib import Path

import numpy as np
from faster_whisper import WhisperModel
from faster_whisper.audio import pad_or_trim
from faster_whisper.tokenizer import Tokenizer

MODEL_DIR = Path(__file__).resolve().parent.parent / "models" / "whisper-small"


@lru_cache(maxsize=1)
def get_model() -> WhisperModel:
    """Load the model once and reuse it. int8 on the CPU leaves the GPU to Ollama."""
    if not (MODEL_DIR / "model.bin").exists():
        raise FileNotFoundError(f"Whisper model not found in {MODEL_DIR}")
    return WhisperModel(str(MODEL_DIR), device="cpu", compute_type="int8")


def live(audio: np.ndarray) -> str:
    """A quick first version of a sentence that is still being spoken.

    Whisper normally fills every recording up to 30 seconds, which takes about 2.5 seconds.
    Here it gets only the sound plus one second. That is much faster, but a little less
    reliable, so transcribe() still writes the final text.
    """
    model = get_model()
    audio = audio[-25 * 16000:]
    features = model.feature_extractor(audio)
    features = pad_or_trim(features, min(3000, features.shape[-1] + 100))
    tokenizer = Tokenizer(model.hf_tokenizer, model.model.is_multilingual, task="transcribe", language="en")
    prompt = model.get_prompt(tokenizer, [], without_timestamps=True, hotwords="Ultron")
    # At most about 6 pieces of words for each second, so it cannot run on.
    longest = len(prompt) + 12 + int(len(audio) / 16000 * 6)
    result = model.model.generate(model.encode(features), [prompt], beam_size=1, max_length=longest,
                                  no_repeat_ngram_size=4, return_no_speech_prob=True)[0]
    if result.no_speech_prob > 0.7:
        return ""
    return tokenizer.decode([t for t in result.sequences_ids[0] if t < tokenizer.eot]).strip()


def transcribe(audio) -> dict:
    """Transcribe a file path, the bytes of an audio file, or samples at 16,000 Hz.

    The VAD filter removes silence first, because Whisper can invent words
    when it is given silence.
    """
    if isinstance(audio, bytes):
        source = io.BytesIO(audio)
    else:
        source = audio if isinstance(audio, np.ndarray) else str(audio)
    model = get_model()
    start = time.perf_counter()
    segments, info = model.transcribe(
        source, language="en", beam_size=5, vad_filter=True, hotwords="Ultron"
    )
    text = " ".join(s.text.strip() for s in segments)  # decoding happens here
    return {
        "text": text,
        "audio_seconds": round(info.duration, 2),
        "stt_seconds": round(time.perf_counter() - start, 2),
    }
