"""Calls the user's own phone for a reminder, through the user's own Twilio account.

It can call one number only: MY_PHONE in .env. No request, model or web page can name
another number. Calls are off until the user turns them on, and at most 10 a day are made,
because Twilio charges for them.
"""
import json
import re
from datetime import date
from pathlib import Path
from xml.sax.saxutils import escape

import httpx

from service import web
from service.keys import key

FILE = Path(__file__).resolve().parent.parent / "storage" / "phone.json"
API = "https://api.twilio.com/2010-04-01"
MOST = 10
NAMES = ("TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_NUMBER", "MY_PHONE")


class Failed(Exception):
    pass


def state() -> dict:
    try:
        saved = json.loads(FILE.read_text("utf-8"))
    except (OSError, ValueError):
        saved = {}
    today = date.today().isoformat()
    return {"away": saved.get("away") is True, "day": today, "calls": saved.get("calls", 0) if saved.get("day") == today else 0}


def store(new: dict) -> None:
    FILE.parent.mkdir(exist_ok=True)
    FILE.write_text(json.dumps(new), "utf-8")


def missing() -> list[str]:
    return [name for name in NAMES if not key(name)]


def info() -> dict:
    now = state()
    return {"ready": not missing(), "missing": missing(), "away": now["away"], "calls_today": now["calls"], "most": MOST}


def set_away(on: bool) -> None:
    store({**state(), "away": on})


def words(text: str) -> str:
    """What the phone says, twice, because the first words are easy to miss."""
    line = f'<Say voice="Polly.Matthew">{escape(text)}</Say>'
    return f'<Response><Pause length="1"/>{line}<Pause length="1"/>{line}</Response>'


def call(text: str) -> None:
    now = state()
    if missing():
        raise Failed("Phone calls are not set up. Add your Twilio details to the .env file.")
    if now["calls"] >= MOST:
        raise Failed(f"I already called you {MOST} times today, so I stopped.")
    account, secret, sender, mine = (key(name).strip() for name in NAMES)
    if not all(re.fullmatch(r"\+[1-9]\d{6,14}", n.replace(" ", "")) for n in (sender, mine)):
        raise Failed("A phone number in .env must start with + and the country code.")
    store({**now, "calls": now["calls"] + 1})  # counted first, so an error cannot repeat calls for ever
    try:
        reply = web.client.post(f"{API}/Accounts/{account}/Calls.json", auth=(account, secret), timeout=web.limit(12),
                                data={"To": mine.replace(" ", ""), "From": sender.replace(" ", ""), "Twiml": words(text[:500])})
    except httpx.HTTPError:
        raise Failed("Twilio is not answering, so I could not call you.")
    if reply.status_code != 201:
        try:
            why = reply.json().get("message", "")
        except ValueError:
            why = ""
        print(f"Phone call failed: status {reply.status_code}", flush=True)
        raise Failed(f"Twilio refused the call. {why}"[:300])
