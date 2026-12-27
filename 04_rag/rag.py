"""Document search: splits data/*.md and *.txt into chunks, embeds them, finds the closest."""
import hashlib
import json
import os
import re
import threading
from pathlib import Path

import httpx
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
INDEX = ROOT / "storage" / "index.json"
OLLAMA = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
EMBED_MODEL = "nomic-embed-text"
CHECK_MODEL = "qwen3-vl:4b-instruct"

MAX_WORDS = 120   # longest chunk
OVERLAP = 25      # words repeated when a long section is split
TOP_K = 3         # chunks given to the LLM
MIN_SCORE = 0.55  # just below the weakest right answer measured by test_rag.py (0.575)

lock = threading.Lock()


def split_words(text: str) -> list[str]:
    """Split a long section into overlapping pieces, so no sentence loses its context."""
    words = text.split()
    if len(words) <= MAX_WORDS:
        return [" ".join(words)]
    step = MAX_WORDS - OVERLAP
    return [" ".join(words[i:i + MAX_WORDS]) for i in range(0, len(words) - OVERLAP, step)]


def chunk_file(path: Path) -> list[dict]:
    """One chunk per heading. The title and heading stay with the text they describe."""
    text = path.read_text("utf-8")
    title = path.stem.replace("_", " ").title()
    if match := re.search(r"^# (.+)$", text, re.M):
        title = match.group(1).strip()
        text = text.replace(match.group(0), "", 1)
    chunks = []
    for part in re.split(r"^(?=## )", text, flags=re.M):
        if not part.strip():
            continue
        section = "Introduction"
        if part.startswith("## "):
            heading, _, part = part.partition("\n")
            section = heading[3:].strip()
        for piece in split_words(part):
            if piece:
                chunks.append({"document": title, "section": section, "file": path.name, "text": piece})
    return chunks


def embed(texts: list[str]) -> np.ndarray:
    """Turn texts into vectors of length 1, so a dot product is the cosine similarity."""
    reply = httpx.post(
        f"{OLLAMA}/api/embed",
        json={"model": EMBED_MODEL, "input": texts, "keep_alive": "6h"}, timeout=60,
    )
    reply.raise_for_status()
    vectors = np.array(reply.json()["embeddings"], dtype=np.float32)
    return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)


def load_index() -> tuple[list[dict], np.ndarray]:
    """Load the saved index, or rebuild it when a document or a setting has changed."""
    files = sorted(p for p in DATA.iterdir() if p.suffix in (".md", ".txt"))
    state = hashlib.sha256(f"{EMBED_MODEL}{MAX_WORDS}{OVERLAP}".encode())
    for path in files:
        state.update(path.name.encode() + path.read_bytes())
    version = state.hexdigest()
    with lock:
        if INDEX.exists():
            saved = json.loads(INDEX.read_text("utf-8"))
            if saved["version"] == version:
                return saved["chunks"], np.array(saved["vectors"], dtype=np.float32)
        chunks = [c for path in files for c in chunk_file(path)]
        if not chunks:
            return [], np.zeros((0, 1), dtype=np.float32)
        # This model expects "search_document" and "search_query" in front of the text.
        vectors = embed([
            f"search_document: {c['document']} - {c['section']}: {c['text']}" for c in chunks
        ])
        INDEX.parent.mkdir(exist_ok=True)
        INDEX.write_text(
            json.dumps({"version": version, "chunks": chunks, "vectors": vectors.tolist()}), "utf-8"
        )
        return chunks, vectors


def name_ultron(question: str) -> str:
    """The documents say "Ultron", but people say "you". Match the documents' wording."""
    for pattern, name in (
        (r"\bdo you\b", "does Ultron"), (r"\bare you\b", "is Ultron"),
        (r"\byour\b", "Ultron's"), (r"\byou\b", "Ultron"),
    ):
        question = re.sub(pattern, name, question, flags=re.I)
    return question


def search(question: str, top_k: int = TOP_K, min_score: float | None = None) -> list[dict]:
    """The chunks closest in meaning to the question, best first.

    The original question decides whether the documents are relevant at all: the
    word "Ultron" alone would raise every score. The reworded one does the ranking.
    """
    limit = MIN_SCORE if min_score is None else min_score
    chunks, vectors = load_index()
    if not chunks:
        return []
    original, reworded = embed(
        [f"search_query: {question}", f"search_query: {name_ultron(question)}"]
    )
    if (vectors @ original).max() < limit:
        return []
    scores = vectors @ reworded
    best = np.argsort(-scores)[:top_k]
    return [{**chunks[i], "score": round(float(scores[i]), 3)} for i in best if scores[i] >= limit]


CHECK_PROMPT = """You check questions for Ultron, a voice assistant app.

Passages from the official Ultron documents:
{passages}

Question from the user: "{question}"
In the question, "you" and "your" mean the Ultron app.

Fill in three fields:
- about_ultron: true only if the user asks for a fact about the Ultron app or its maker: its features, price, devices, technology, support, privacy, rules or company. A question about a trial, price, discount, refund or subscription that names no other company is also about Ultron. False for general knowledge, requests to do something, opinions, greetings, facts about the user, and other companies or products.
- quote: copy, word for word, the one sentence from the passages that directly answers the question, including a sentence that says something is not allowed or not possible. Leave it empty if no sentence does. A sentence on a similar subject is not an answer: a sentence about making payments does not answer what the app costs.
- answered: true only if the quote, on its own, answers the question."""

CHECK_FORMAT = {
    "type": "object",
    "properties": {
        "about_ultron": {"type": "boolean"},
        "quote": {"type": "string"},
        "answered": {"type": "boolean"},
    },
    "required": ["about_ultron", "quote", "answered"],
}


MENTIONS_ULTRON = re.compile(r"\b(you|your|yours|ultron|this (app|assistant))\b", re.I)
ABOUT_ULTRON = re.compile(r"\b(your|ultron's)\b", re.I)
SMALL_TALK = re.compile(
    r"\b(who|what) are you\b|\bhow are you\b|\byour (name|opinion|view|thoughts?|favou?rite|help)\b", re.I)
FOLLOW_UP = re.compile(  # about this conversation, so the memory answers it, not the documents
    r"\b(you|i) just\b|\bdid (you|i) (just )?(say|tell|mean|read|see|ask)\b|\byour (last|previous) answer\b", re.I)
CLOSE_SCORE = 0.65  # needed when a question does not mention Ultron, such as "maximum image size"


def is_about_ultron(question: str, model_says: bool, best_score: float) -> bool:
    """Simple rules correct the small model where its judgement was unreliable in tests."""
    if SMALL_TALK.search(question) or FOLLOW_UP.search(question):
        return False
    if ABOUT_ULTRON.search(question):
        return True
    if MENTIONS_ULTRON.search(question):
        return model_says
    return model_says and best_score >= CLOSE_SCORE


def matches(quote: str, text: str) -> bool:
    """True if nearly all words of the quote are in the passage. Allows tiny copying slips."""
    words = plain(quote).split()
    available = set(plain(text).split())
    return len(words) >= 3 and sum(w in available for w in words) / len(words) >= 0.9


def plain(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", text.lower()))


def check(question: str) -> dict:
    """Ask the small local model to judge before it answers.

    Asked to answer and to judge at once, it often invents facts about itself.
    Asked only to find the sentence that answers, it is more reliable, and code can
    check that the sentence exists. If not, the workflow refuses.
    """
    passages = search(question, min_score=0)
    prompt = CHECK_PROMPT.format(
        passages="\n".join(f"- {p['section']}: {p['text']}" for p in passages),
        question=question.replace('"', "'"),
    )
    reply = httpx.post(
        f"{OLLAMA}/api/chat",
        json={
            "model": CHECK_MODEL, "stream": False, "keep_alive": "30m", "format": CHECK_FORMAT,
            "options": {"temperature": 0, "num_ctx": 4096, "num_predict": 120},
            "messages": [{"role": "user", "content": prompt}],
        },
        timeout=30,
    )
    reply.raise_for_status()
    result = json.loads(reply.json()["message"]["content"])
    best_score = max((p["score"] for p in search(question, 1, 0)), default=0.0)
    about = is_about_ultron(question, result["about_ultron"], best_score)
    # Do not trust the quote: keep it only if a passage really contains it.
    source = [p for p in passages if matches(result["quote"], p["text"])]
    answered = result["answered"] and bool(source)
    return {
        "refuse": about and not answered and bool(MENTIONS_ULTRON.search(question)),
        "passages": source[:1] if about and answered else [],
    }
