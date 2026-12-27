"""Self-upgrading: Ultron writes a small new ability, tests it and asks before installing it.

An ability is one JavaScript function that turns text into text. It runs in skill_box.mjs,
where it cannot see files, programs, keys or the conversation. It can read web pages only
from the sites that the user saw and allowed. Ultron cannot change its own rules, its
permissions or the rest of its code this way.
"""
import json
import re
import shutil
import subprocess
import threading
import uuid
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

import httpx

import research
from service import groq

FOLDER = Path(__file__).resolve().parent.parent / "storage" / "skills"
BOX = Path(__file__).with_name("skill_box.mjs")
SECONDS = 20
MOST = 30
TRIES = 3
ASKED = re.compile(r"^(?:(?:hey|ok|okay|ultron|please|can you|could you|i want you to)[\s,]+)*"
                   r"(?:upgrade yourself(?: so (?:that )?you can| to(?: be able to)?| with)?|learn(?: how)? to|teach yourself(?: how)?(?: to)?|"
                   r"(?:add|create|build|install|give yourself)(?: yourself)? (?:a |an )?(?:new )?(?:ability|skill|feature|upgrade)(?: to| that can| that| for| which can| which)?|be able to)\b[\s:,]*(.{4,400})$", re.I | re.S)
BANNED = re.compile(r"\b(?:import|require|process|globalThis|eval|Function|constructor|__\w+)\b")
drafts: dict[str, dict] = {}
lock = threading.Lock()
ORDERS = """You extend a voice assistant with one small ability, written as plain JavaScript.
Reply with one JSON object and nothing else:
{"possible": true, "name": "<a name for this ability, like tide_times>", "description": "when to use it, one sentence", "input": "what text the function receives",
 "sites": ["api.example.org"], "example": "a realistic input", "code": "async function run(input) { ... return 'text'; }"}
Rules for the code:
- Define exactly: async function run(input). It receives one string and returns one short string that sounds natural when spoken, without Markdown.
- Only standard JavaScript: Math, Date, JSON, String, Array, RegExp, Intl. There is no console, no fetch, no require, no timers, no DOM.
- To read the web, use: const text = await get("https://..."). It returns the page text. Only https, at most 5 pages. List every host in "sites".
- Use only free public addresses that need no key or account, and that you are sure exist. If none is needed, "sites" is [].
- The example must be an input that the code can really handle, in the format that "input" describes. Accept free wording where you can.
- Handle bad input by returning a sentence that says what is missing. Never invent data. If the web gives an error, let it fail.
- Never use the words import, require, process, globalThis, eval, Function or constructor.
If the wish needs files, programs, devices, accounts, messages, payments, other people's private data, a screen, running in the background, or changes to the assistant's own rules, reply:
{"possible": false, "reason": "one short sentence that says why, spoken to the user"}"""


# Tested on 25 December 2026. Most other free addresses that a model remembers now need a key.
SITES = """Addresses that work without a key. If one of them fits, use it and no other:
- https://open.er-api.com/v6/latest/USD returns {"rates": {"EUR": 0.85, "MAD": 9.1, ...}}: units of each currency for 1 USD, for all currencies. Replace USD with any code.
- https://geocoding-api.open-meteo.com/v1/search?name=Rabat&count=1 returns {"results": [{"name", "country", "latitude", "longitude", "timezone"}]}
- https://api.open-meteo.com/v1/forecast?latitude=34&longitude=-6.8&current=temperature_2m,wind_speed_10m,precipitation returns {"current": {"temperature_2m": 14.2, ...}}
- https://api.coinbase.com/v2/prices/BTC-USD/spot returns {"data": {"amount": "87000.1", "currency": "USD"}}
- https://api.dictionaryapi.dev/api/v2/entries/en/tide returns [{"meanings": [{"partOfSpeech", "definitions": [{"definition"}]}]}]
- https://date.nager.at/api/v3/PublicHolidays/2026/MA returns [{"date": "2026-01-01", "name": "New Year's Day"}]: year and country code."""


class Failed(Exception):
    pass


def wanted(message: str) -> str | None:
    found = ASKED.match(message.strip())
    return found[1].rstrip(" .!") if found and "?" not in message else None


def check(skill: dict) -> str:
    """The first thing that is wrong with a draft, or an empty text."""
    if not re.fullmatch(r"[a-z][a-z0-9_]{2,40}", str(skill.get("name", ""))):
        return "The name must be snake_case."
    for part, longest in (("description", 300), ("input", 200), ("example", 300), ("code", 6000)):
        if not isinstance(skill.get(part), str) or not skill[part].strip() or len(skill[part]) > longest:
            return f"{part} is missing or too long."
    if found := BANNED.search(skill["code"]):
        return f"The code must not contain {found[0]}."
    if not re.search(r"async function run\s*\(", skill["code"]):
        return "The code must define async function run(input)."
    sites = skill.get("sites")
    if not isinstance(sites, list) or len(sites) > 3 or not all(isinstance(s, str) and re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+", s) for s in sites):
        return "sites must be a list of at most three host names."
    return ""


def page(url: str, sites: list[str]) -> str:
    if urlsplit(url).hostname not in sites:
        raise research.Failed(f"{urlsplit(url).hostname} is not in the list of sites")
    return research.download(url, "", 400_000, sites).decode("utf-8", "replace")


def run_code(code: str, text: str, sites: list[str]) -> str:
    node = shutil.which("node")
    if not node:
        raise Failed("Node.js is missing, so abilities cannot run.")
    command = [node, "--permission", f"--allow-fs-read={BOX}", "--disallow-code-generation-from-strings", "--max-old-space-size=128", "--no-warnings", str(BOX)]
    # An empty environment, so no key can leak into the box.
    box = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8",
                           env={"SYSTEMROOT": "C:\\Windows"}, creationflags=subprocess.CREATE_NO_WINDOW)
    watch = threading.Timer(SECONDS, box.kill)
    watch.start()
    try:
        def send(message: dict) -> None:
            box.stdin.write(json.dumps(message) + "\n")
            box.stdin.flush()

        send({"code": code, "input": text[:2000]})
        for line in box.stdout:
            message = json.loads(line)
            if "answer" in message:
                if not message["answer"].strip() or message["answer"] == "undefined":
                    raise Failed("It gave no answer.")
                return message["answer"]
            if "error" in message:
                raise Failed(message["error"])
            try:
                send({"text": page(message["get"], sites)})
            except (research.Failed, httpx.HTTPError, OSError, ValueError) as why:
                send({"error": f"The page did not load: {why or type(why).__name__}"})
        raise Failed("It took too long.")
    except (OSError, ValueError) as why:
        raise Failed(f"The ability broke: {type(why).__name__}")
    finally:
        watch.cancel()
        box.kill()
        box.wait()


def judge(wish: str, skill: dict) -> str:
    """A second look at the test: an ability that answers with an excuse has not passed."""
    question = (f"Wish: {wish}\nInput: {skill['example']}\nOutput: {skill['test']}\n\n"
                "Does the output really fulfil the wish for this input? An error, an excuse, a question back or an obviously wrong result does not. "
                'Rates, prices, weather and other live values come from a live source and your memory is old, so never judge such numbers themselves. Reply with JSON: {"good": true or false, "why": "one short sentence"}')
    try:
        text = groq.chat({"messages": [{"role": "user", "content": question}], "temperature": 0, "max_completion_tokens": 500,
                          "response_format": {"type": "json_object"}}, seconds=20)["choices"][0]["message"]["content"]
        verdict = json.loads(text)
    except (groq.Failed, TypeError, ValueError):
        return "I could not check the result."
    return "" if verdict.get("good") is True else f"The test gave: {skill['test'][:200]} ({str(verdict.get('why', ''))[:200]})"


def build(wish: str) -> dict:
    """Write, check and test a draft. It is not installed yet."""
    if len(load()) >= MOST:
        raise Failed(f"I already have {MOST} abilities. Remove one in Settings first.")
    messages = [{"role": "system", "content": ORDERS}, {"role": "user", "content": f"{SITES}\n\nThe assistant should be able to: {wish}"}]
    problem = ""
    for _ in range(TRIES):
        try:
            text = groq.chat({"messages": messages, "temperature": 0.2, "max_completion_tokens": 2200, "response_format": {"type": "json_object"}},
                             seconds=30)["choices"][0]["message"]["content"]
        except groq.Failed:
            raise Failed("I need Groq to write a new ability, and it is not answering.")
        try:
            skill = json.loads(text)
        except (TypeError, ValueError):
            skill = {}
        if skill.get("possible") is False:
            raise Failed(str(skill.get("reason") or "I cannot learn that.")[:300])
        problem = check(skill)
        if not problem:
            skill = {k: skill[k] for k in ("name", "description", "input", "sites", "example", "code")}
            try:
                skill["test"] = run_code(skill["code"], skill["example"], skill["sites"])
                if wrong := judge(wish, skill):
                    raise Failed(wrong)
                draft = uuid.uuid4().hex
                drafts.clear()
                drafts[draft] = skill
                return {"draft": draft, **skill}
            except Failed as why:
                problem = str(why)
        print(f"Ability draft failed: {problem}", flush=True)
        messages += [{"role": "assistant", "content": text or ""}, {"role": "user", "content": f"That did not work: {problem} Send a corrected JSON object. If an address fails, use one from the list."}]
    raise Failed(f"I tried {TRIES} times, but the new ability did not pass its test. {problem}")


def install(draft: str) -> dict:
    skill = drafts.pop(draft, None)
    if not skill:
        raise Failed("That draft is gone. Ask me again.")
    FOLDER.mkdir(parents=True, exist_ok=True)
    (FOLDER / f"{skill['name']}.json").write_text(json.dumps({**skill, "added": datetime.now().isoformat(timespec="seconds")}, indent=2, ensure_ascii=False), "utf-8")
    return skill


def load() -> list[dict]:
    skills = []
    for file in sorted(FOLDER.glob("*.json")) if FOLDER.exists() else []:
        try:
            skill = json.loads(file.read_text("utf-8"))
        except (OSError, ValueError):
            continue
        if not check(skill) and skill["name"] == file.stem:  # also after somebody edited the file
            skills.append(skill)
    return skills


def remove(name: str) -> bool:
    skill = next((s for s in load() if s["name"] == name), None)
    if skill:
        (FOLDER / f"{skill['name']}.json").unlink()
    return bool(skill)


def use(name: str, text: str) -> str:
    skill = next((s for s in load() if s["name"] == name), None)
    if not skill:
        raise Failed("I do not have that ability.")
    return run_code(skill["code"], text, skill["sites"])
