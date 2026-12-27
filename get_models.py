"""Downloads the speech models Ultron needs into the models folder (about 580 MB).

Run once: .venv\\Scripts\\python.exe get_models.py
Files that are already there are kept.
"""
from pathlib import Path

import httpx

MODELS = Path(__file__).resolve().parent / "models"
WHISPER = "https://huggingface.co/Systran/faster-whisper-small/resolve/main/"
PIPER = "https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/ryan/high/"
WAKE = "https://github.com/dscripka/openWakeWord/releases/download/v0.5.1/"
FILES = {
    "whisper-small": [WHISPER + name for name in ("config.json", "model.bin", "tokenizer.json", "vocabulary.txt")],
    "piper": [PIPER + name for name in ("en_US-ryan-high.onnx", "en_US-ryan-high.onnx.json")],
    "wakeword": [WAKE + name for name in ("melspectrogram.onnx", "embedding_model.onnx")],
}


def fetch(url: str, target: Path) -> None:
    """Download to a temporary name first, so a broken download never looks finished."""
    part = target.with_name(target.name + ".part")
    with httpx.stream("GET", url, follow_redirects=True, timeout=60) as reply:
        reply.raise_for_status()
        total, done = int(reply.headers.get("content-length", 0)), 0
        with part.open("wb") as file:
            for piece in reply.iter_bytes(1 << 20):
                done += file.write(piece)
                print(f"\r{target.name}: {done / 1e6:.0f} MB", end="", flush=True)
    print()
    if total and "content-encoding" not in reply.headers and done != total:
        part.unlink()
        raise SystemExit(f"{target.name} is incomplete. Run this again.")
    part.replace(target)


def main() -> None:
    for folder, urls in FILES.items():
        (MODELS / folder).mkdir(parents=True, exist_ok=True)
        for url in urls:
            target = MODELS / folder / url.rsplit("/", 1)[1]
            if target.exists():
                print(f"{target.name}: already here")
            else:
                fetch(url, target)
    print("All speech models are ready.")


if __name__ == "__main__":
    main()
