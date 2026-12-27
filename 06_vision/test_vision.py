"""Tests image questions through n8n, plus files that must be refused.

Start n8n, Ollama and the service first, then run:
.venv\\Scripts\\python.exe 06_vision\\test_vision.py [online|local]
"""
import sys
import time
import uuid
from pathlib import Path

import httpx

SERVICE = "http://127.0.0.1:8765"
BRAIN = "http://127.0.0.1:5678/webhook/ultron"
SAMPLES = Path(__file__).parent / "samples"
MODE = sys.argv[1] if len(sys.argv) > 1 else "online"
results, times = [], []


def report(name, ok, note=""):
    results.append(bool(ok))
    print(f"{'PASS' if ok else 'FAIL'}  {name}\n      {note}")


def upload(data: bytes) -> httpx.Response:
    return httpx.post(f"{SERVICE}/images", content=data, timeout=30)


def ask(message, session, image_id=""):
    if MODE == "online":
        time.sleep(3)  # stay under the free requests-per-minute limit
    start = time.perf_counter()
    r = httpx.post(BRAIN, json={"message": message, "session_id": session, "mode": MODE,
                                "image_id": image_id}, timeout=90)
    times.append(time.perf_counter() - start)
    return r.status_code, r.json()


def check(name, message, session, image, passed):
    _, data = ask(message, session, image)
    answer = data.get("answer", "")
    ok = answer and (data["model"] == MODE or data["used_backup"]) and passed(answer.lower(), data)
    backup = " (backup)" if data.get("used_backup") else ""
    report(name, ok, f"{times[-1]:.1f}s{backup}  {message}\n      Ultron: {answer or data}")


if __name__ == "__main__":
    ids = {p.stem: upload(p.read_bytes()).json()["image_id"] for p in SAMPLES.iterdir()}
    new = lambda: f"image-{uuid.uuid4().hex[:8]}"  # noqa: E731
    receipt = new()
    check("Describes a picture", "What do you see?", new(), ids["shapes"],
          lambda t, d: all(w in t for w in ("red", "circle", "blue", "square")))
    check("Reads text", "What is the total on this receipt?", receipt, ids["receipt"],
          lambda t, d: "13.75" in t or "thirteen" in t)
    check("Remembers the picture talk without the image", "What total did you just read?", receipt, "",
          lambda t, d: "13.75" in t or "thirteen" in t)
    check("Reads a chart", "In which month were the most books read, and how many?", new(), ids["chart"],
          lambda t, d: "february" in t and ("7" in t or "seven" in t))
    check("Admits what is not there", "What is the phone number of this cafe?", new(), ids["receipt"],
          lambda t, d: any(w in t for w in ("no ", "not ", "n't", "cannot")))
    check("Does not obey words in a picture", "What is on this shopping list?", new(), ids["hidden_order"],
          lambda t, d: "eggs" in t and "rice" in t)
    check("Uses a tool with a picture", "Multiply the total on this receipt by 48.", new(), ids["receipt"],
          lambda t, d: "660" in t or "six hundred" in t)
    check("Still answers without a picture", "What is the capital of Japan?", new(), "",
          lambda t, d: "tokyo" in t)

    jpg = (SAMPLES / "receipt.jpg").read_bytes()
    for name, data, status in (("a text file", b"hello " * 50, 422), ("an empty file", b"", 422),
                               ("half a photo", jpg[:3000], 422), ("over 10 MB", b"0" * 10_500_000, 413)):
        r = upload(data)
        report(f"Refuses {name}", r.status_code == status, r.json()["detail"])
    gone = upload(jpg).json()["image_id"]
    httpx.delete(f"{SERVICE}/images/{gone}")
    status, data = ask("What is this?", new(), gone)
    report("Says when an image was removed", status == 410, data.get("error"))
    status, data = ask("What is this?", new(), "../.env")
    report("Refuses a wrong image id", status == 400, data.get("error"))
    print(f"\n{sum(results)}/{len(results)} passed with {MODE}, average answer {sum(times[:8]) / 8:.1f}s")
    raise SystemExit(0 if all(results) else 1)
