"""Checks documents, self-written abilities and phone calls, without the internet or real calls.

Run: .venv\\Scripts\\python.exe 08_enhancements\\test_new_powers.py
"""
import io
import sys
import tempfile
import xml.dom.minidom
import zipfile
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import documents
import phone
import research
import skills

passed = total = 0


def check(name, good, got=""):
    global passed, total
    total += 1
    passed += bool(good)
    if not good:
        print(f"FAIL {name}: {got}")


# ---------- Documents ----------
WISHES = {
    "Write a PDF about volcanoes and save it to my desktop": ("pdf", False, False), "make me a word document with a packing list for Rome": ("docx", False, False),
    "Save that as a PDF.": ("pdf", True, False), "Hey Ultron, create a text file with ten jokes": ("txt", False, False),
    "write a pdf report about the latest AI news": ("pdf", False, True), "turn your answer into a Word document": ("docx", True, False),
    "I need a one page document about healthy sleep": ("docx", False, False),
    "write a document": None, "Create my document folder": None, "What is a PDF?": None, "Tell me a story": None, "Open my PDF": None, "summarise my document": None,
}
for text, right in WISHES.items():
    got = documents.wanted(text)
    check(text, got is None if right is None else got and (got["kind"], got["keep"], got["web"]) == right, got)
title, blocks = documents.parse("# Rome & <you>\n\nA **bold** start\nthat goes on.\n\n## Pack\n- shoes\n1. hat\n---\nEnd.")
check("parse", title == "Rome & <you>" and [b["type"] for b in blocks] == ["p", "h", "li", "li", "p"] and blocks[0]["text"] == "A bold start that goes on.", blocks)
pack = zipfile.ZipFile(io.BytesIO(documents.docx(title, [*blocks, {"type": "p", "text": "é مرحبا \x07"}])))
for name in pack.namelist():
    xml.dom.minidom.parseString(pack.read(name))
check("word file", "Rome &amp; &lt;you&gt;" in pack.read("word/document.xml").decode() and len(pack.namelist()) == 5)

# ---------- The box for abilities ----------
RUN = "async function run(input) { %s }"


def outcome(code, text="5", sites=()):
    try:
        return "ANSWER " + skills.run_code(RUN % code, text, list(sites))
    except skills.Failed as why:
        return "ERROR " + str(why)


check("runs", outcome("return `Double is ${Number(input) * 2}.`;") == "ANSWER Double is 10.", outcome("return `Double is ${Number(input) * 2}.`;"))
ESCAPES = {  # these skip the word check on purpose, to test the box itself
    "process": "return 'OUT ' + process.pid;", "require": "return 'OUT ' + require('fs');", "fetch": "return 'OUT ' + await fetch('https://example.com');",
    "constructor": "return 'OUT ' + this.constructor.constructor('return process')().pid;",
    "get's constructor": "return 'OUT ' + get.constructor('return process')().pid;",
    "promise constructor": "return 'OUT ' + get('x').constructor.constructor('return process')().pid;",
    "import file": "return 'OUT ' + (await import('node:fs')).readdirSync('.');",
    "import error": "try { await import('node:fs'); } catch (e) { return 'OUT ' + e.constructor.constructor('return process')().pid; }",
    "deep error": "const f = () => f(); try { f(); } catch (e) { return 'OUT ' + e.constructor.constructor('return process')().pid; }",
    "eval": "return 'OUT ' + eval('1+1');",
}
for name, code in ESCAPES.items():
    got = outcome(code)
    check(f"box holds: {name}", got.startswith("ERROR"), got)
check("other site refused", "did not load" in outcome("return await get('https://example.com/');", sites=["api.example.org"]))
check("own network refused", "did not load" in outcome("return await get('https://127.0.0.1:8765/health');", sites=["127.0.0.1"]))
check("no endless loop", outcome("while (true) {}").startswith("ERROR"))
GOOD = {"name": "add_one", "description": "a", "input": "b", "example": "1", "sites": ["api.example.org"], "code": RUN % "return input;"}
check("good draft", skills.check(GOOD) == "", skills.check(GOOD))
for part, value in (("name", "../evil"), ("code", RUN % "return process.pid;"), ("code", "return 1"), ("sites", ["a.com/x"]), ("sites", ["localhost"]), ("sites", "a.com")):
    check(f"bad draft {part} {value}", skills.check({**GOOD, part: value}))
skills.FOLDER = Path(tempfile.mkdtemp())
skills.drafts["d"] = GOOD
skills.install("d")
check("installed", [s["name"] for s in skills.load()] == ["add_one"] and skills.use("add_one", "7") == "7")
check("draft works once", not skills.drafts)
check("removed", skills.remove("add_one") and not skills.load())
WANTS = {"Learn to convert currencies": "convert currencies", "Upgrade yourself so you can count words in a text": "count words in a text",
         "Hey Ultron, add a new ability to roll dice": "roll dice", "teach yourself how to make passwords": "make passwords",
         "Can you learn to swim?": None, "I want to learn to cook": None, "What can you learn": None}
for text, right in WANTS.items():
    check(text, skills.wanted(text) == right, skills.wanted(text))

# ---------- Phone ----------
phone.FILE = Path(tempfile.mkdtemp()) / "phone.json"
KEYS = {}
phone.key = lambda name: KEYS.get(name, "")
sent = []


def fake(request):
    sent.append(httpx.QueryParams(request.content.decode()))
    return httpx.Response(201, json={"sid": "test"})


phone.web = type("web", (), {"client": httpx.Client(transport=httpx.MockTransport(fake)), "limit": staticmethod(lambda s: s)})


def refused(text="x"):
    try:
        phone.call(text)
    except phone.Failed as why:
        return str(why)
    return ""


check("not set up", "not set up" in refused() and not sent)
KEYS.update(TWILIO_ACCOUNT_SID="AC1", TWILIO_AUTH_TOKEN="t", TWILIO_NUMBER="+15005550006", MY_PHONE="0612345678")
check("bad number", "country code" in refused() and not sent)
KEYS["MY_PHONE"] = "+212 612345678"
phone.call("Tea & <cake>")
check("calls my phone", sent[0]["To"] == "+212612345678" and "Tea &amp; &lt;cake&gt;" in sent[0]["Twiml"], sent)
for _ in range(phone.MOST):
    refused()
check("daily limit", len(sent) == phone.MOST and "10 times" in refused(), len(sent))
check("off at first", phone.info()["away"] is False)
print(f"{passed}/{total} passed")
