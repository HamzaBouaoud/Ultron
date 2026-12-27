"""Try it: python 02_speech_to_text/record.py [seconds]   or   record.py file.wav"""
import io
import sys
import wave

from stt import get_model, transcribe

RATE = 16000


def record(seconds: float) -> bytes:
    import sounddevice as sd

    audio = sd.rec(int(seconds * RATE), samplerate=RATE, channels=1, dtype="int16")
    sd.wait()
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(RATE)
        f.writeframes(audio.tobytes())
    return buffer.getvalue()


if __name__ == "__main__":
    arg = sys.argv[1] if len(sys.argv) > 1 else "5"
    if arg.replace(".", "", 1).isdigit():
        get_model()  # load first, so recording starts on time
        print(f"Speak now ({arg} seconds)...")
        result = transcribe(record(float(arg)))
    else:
        result = transcribe(arg)
    print("I heard:", result["text"] or "(no speech detected)")
    print(f"{result['audio_seconds']} s of audio, transcribed in {result['stt_seconds']} s")
