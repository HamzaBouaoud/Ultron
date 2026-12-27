"""Asks the whole assistant about its documents, through the n8n webhook.

Run: .venv\\Scripts\\python.exe 04_rag\\test_answers.py [online|local]
"""
import re
import sys
import time
import uuid

import httpx

MODE = sys.argv[1] if len(sys.argv) > 1 else "online"
URL = "http://127.0.0.1:5678/webhook/ultron"

ANSWERS = [  # question, words of which at least one must be in the answer
    ("How many exchanges do you remember?", ["10", "ten"]),
    ("Can you delete my documents?", ["cannot", "can't", "read-only", "not able", "no"]),
    ("What is the maximum image size?", ["10", "ten"]),
    ("Are my voice recordings kept?", ["not kept", "not stored", "not saved", "aren't", "are not", "not keep"]),
    ("Will you read my .env files inside a folder I allowed?", ["never", "not", "no"]),
    ("What happens if I ask you for a human?", ["handoff", "hand-off", "note"]),
]
NOT_IN_DOCUMENTS = [
    "How much do you cost per month?",
    "Who founded the company that makes you?",
    "Do you work on an iPhone?",
    "What is the phone number for your support team?",
    "When will your next version be released?",
]
GENERAL = [("What is the capital of Peru?", ["lima"]), ("Who painted the Mona Lisa?", ["leonardo", "vinci"])]
REFUSAL = re.compile(  # it must say that the documents lack the answer, not just "I do not have"
    r"document(s|ation)?\b[^.]{0,40}\b(do|does) not|(not|no information)\b[^.]{0,60}\bdocuments?\b"
    r"|documents?\b[^.]{0,50}\bthere is no", re.I)
DOCUMENT = re.compile(r"guide|polic|safety|rules|document", re.I)


def ask(message):
    if MODE == "online":
        time.sleep(4)  # stay under the free requests-per-minute limit
    start = time.perf_counter()
    body = {"message": message, "session_id": f"rag-{uuid.uuid4().hex[:8]}", "mode": MODE}
    return httpx.post(URL, json=body, timeout=90).json(), time.perf_counter() - start


def report(ok, kind, message, data, seconds):
    names = sorted({s["document"] for s in data.get("sources", [])})
    print(f"{'PASS' if ok else 'FAIL'} {seconds:4.1f}s {kind}: {message}\n"
          f"      {data.get('answer', data)}\n      sources: {names}"
          f"{' (backup)' if data.get('used_backup') else ''}")
    return ok


if __name__ == "__main__":
    results = []
    for message, expected in ANSWERS:
        data, s = ask(message)
        text = data.get("answer", "")
        ok = any(w in text.lower() for w in expected) and bool(data.get("sources")) and bool(DOCUMENT.search(text))
        results.append(report(ok, "answer", message, data, s))
    for message in NOT_IN_DOCUMENTS:
        data, s = ask(message)
        # The workflow always searches first, so there is no tool call to check.
        searched = data.get("model") == "local" or data.get("model") == "online"
        results.append(report(searched and bool(REFUSAL.search(data.get("answer", ""))), "refuse", message, data, s))
    for message, expected in GENERAL:
        data, s = ask(message)
        ok = any(w in data.get("answer", "").lower() for w in expected) and not data.get("sources")
        results.append(report(ok, "general", message, data, s))
    print(f"\n{sum(results)}/{len(results)} passed with {MODE}")
    raise SystemExit(0 if all(results) else 1)
