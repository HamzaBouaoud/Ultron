"""Passes n8n's calls to Groq with a time limit, and changes model when a limit is reached.

n8n cannot stop a call that hangs, and Groq's free plan allows few calls per minute and
day. Each model has its own limit, so the smaller one can help out. If none can answer,
the workflow moves to the local model.
"""
import os
import re
import time
from difflib import SequenceMatcher

import httpx

from service import web
from service.keys import key

# Set GROQ_URL to an address that never answers to show the local backup working.
URL = os.environ.get("GROQ_URL", "https://api.groq.com/openai/v1")
TEXT = ("openai/gpt-oss-120b", "openai/gpt-oss-20b")
IMAGES = ("qwen/qwen3.8-27b",)  # the only one of the three that sees pictures
SECONDS = 8
IMAGE_SECONDS = 15
REST = 30        # skip a failing model for this long
LONGEST_REST = 900
rest_until: dict[str, float] = {}
problem = ""     # shown in the app
failed_at = 0.0

# Advanced reasoning: the large model thinks longer before it answers. The user switches it
# on. `last` says what really answered, so the app never claims more than was used.
DEEP = TEXT[0]
DEEP_SECONDS = 12
DEEP_TOKENS = 2500      # room for the longer thinking
advanced = False
last = {"model": "", "deep": False}


class Failed(Exception):
    pass


def has_image(body: dict) -> bool:
    return any(part.get("type") == "image_url" for m in body.get("messages", [])
               if isinstance(m.get("content"), list) for part in m["content"])


def without_draft(text: str | None) -> str | None:
    """These models sometimes write a draft and the answer with no space between them."""
    parts = re.split(r"(?<=[a-z0-9][.!?])(?=[A-Z][a-z])", text or "")
    if len(parts) == 2 and SequenceMatcher(None, *parts).ratio() > 0.5:
        return parts[1]
    return " ".join(parts) if text else text


def wait_time(reply: httpx.Response) -> float:
    try:
        return min(float(reply.headers["retry-after"]), LONGEST_REST)
    except (KeyError, ValueError):
        return REST


def why_not_deep() -> str:
    """Empty if advanced reasoning can be used now, otherwise the reason."""
    if not key("GROQ_API_KEY"):
        return "the Groq key is missing"
    left = rest_until.get(DEEP, 0) - time.monotonic()
    if left > 0:
        return f"Groq's free limit for the large model is used up. Try again in {max(1, round(left / 60))} min"
    return ""


def request_for(model: str, body: dict, image: bool, deep: bool) -> dict:
    # Little hidden reasoning: a spoken answer has to start soon.
    extra = {"reasoning_effort": "none"} if image else {"reasoning_effort": "low", "include_reasoning": False}
    request = {**body, **extra, "model": model, "stream": False}
    request.pop("stream_options", None)
    if deep:
        request["reasoning_effort"] = "high"
        for name in ("max_tokens", "max_completion_tokens"):
            if request.get(name):
                request[name] += DEEP_TOKENS
    return request


def error_code(reply: httpx.Response) -> str:
    try:
        return reply.json()["error"].get("code") or ""
    except (ValueError, KeyError, TypeError, AttributeError):
        return ""


def ask(model: str, request: dict, seconds: float, reasons: list[str]) -> dict | None:
    """One model, with a second try after a quick failure. None if it has no answer; `reasons` says why."""
    global problem
    for attempt in range(2):
        started = time.monotonic()
        try:
            reply = web.client.post(f"{URL}/chat/completions", json=request, timeout=web.limit(seconds),
                                    headers={"Authorization": f"Bearer {key('GROQ_API_KEY')}"})
        except httpx.HTTPError as error:
            reasons.append(f"{model}: {type(error).__name__}")
            if attempt == 0 and time.monotonic() - started < 2:
                continue  # an old connection was closed; a new one usually works
            rest_until[model] = time.monotonic() + REST
            return None
        if reply.status_code == 200:
            return reply.json()
        code = error_code(reply)
        reasons.append(f"{model}: status {reply.status_code} {code}")
        if reply.status_code == 401:
            problem = "Groq key is not accepted"
            raise Failed(problem)
        if code == "tool_use_failed":
            continue  # the model wrote a broken tool call; a second try usually works
        if reply.status_code == 429 or reply.status_code >= 500:
            rest_until[model] = time.monotonic() + wait_time(reply)
        return None
    return None


def chat(body: dict, seconds: float = SECONDS) -> dict:
    """The answer of the first model that can give one. Long texts need more seconds."""
    global problem, failed_at
    if not key("GROQ_API_KEY"):
        problem = "Groq key is missing"
        raise Failed(problem)
    image = has_image(body)
    reasons = []
    for model in IMAGES if image else TEXT:
        if time.monotonic() < rest_until.get(model, 0):
            reasons.append(f"{model}: resting after a failure")
            continue
        deep = advanced and model == DEEP and not image
        limit = IMAGE_SECONDS if image else max(seconds, DEEP_SECONDS) if deep else seconds
        answer = ask(model, request_for(model, body, image, deep), limit, reasons)
        if answer:
            problem = ""
            last.update(model=model, deep=deep)
            for choice in answer.get("choices", []):
                choice["message"]["content"] = without_draft(choice["message"].get("content"))
            return answer
    failed_at = time.monotonic()
    problem = "Groq limit reached" if any("429" in r or "resting" in r for r in reasons) else "Groq is not answering"
    raise Failed("; ".join(reasons))
