"""Checks the picture cards and advanced reasoning. Uses no key and no language model.

Run it from the project folder: .venv\\Scripts\\python.exe 08_enhancements\\test_visuals.py
The last three checks use the internet (Open-Meteo and OpenStreetMap).
"""
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "08_enhancements")]
import visuals  # noqa: E402
from service import groq  # noqa: E402

good = total = 0


def check(name: str, found, wanted) -> None:
    global good, total
    total += 1
    good += found == wanted
    print(f"{'ok  ' if found == wanted else 'FAIL'} {name}" + ("" if found == wanted else f": {found!r}, not {wanted!r}"))


# What may leave this PC: only the subject, and nothing about the user
for question, wanted in {
    "Hey Ultron, who is Marie Curie?": ["Marie Curie"], "Where is Marrakesh": ["Marrakesh"],
    "Compare France and Germany.": ["France", "Germany"], "What is the difference between iron and steel?": ["iron", "steel"],
    "Who am I?": [], "Where are my keys?": [], "What is my email?": [], "What is a@b.com?": [], "What is 123456789?": [],
    "What is the capital of Peru?": [], "What is 12 times 9?": [], "Open Calculator": [],
}.items():
    check(f"subject of: {question}", visuals.subjects(question), wanted)

# Facts keep the exactness of their source
check("a full date", visuals.day({"time": "+1867-11-07T00:00:00Z", "precision": 11}), "7 November 1867")
check("only a year", visuals.day({"time": "+1867-00-00T00:00:00Z", "precision": 9}), "1867")
check("before Christ", visuals.day({"time": "-0044-03-15T00:00:00Z", "precision": 11}), "15 March 44 BC")
check("only a century is left out", visuals.day({"time": "+1800-00-00T00:00:00Z", "precision": 7}), "")
check("a known unit", visuals.amount({"amount": "+324", "unit": "http://www.wikidata.org/entity/Q11573"}), ("324 m", 324.0))
check("an unknown unit is left out", visuals.amount({"amount": "+5", "unit": "http://www.wikidata.org/entity/Q999"}), None)


def claim(value: str, rank: str = "normal", ended: bool = False) -> dict:
    return {"rank": rank, "mainsnak": {"snaktype": "value", "value": value}, "qualifiers": {"P582": []} if ended else {}}


names = [c["mainsnak"]["value"] for c in visuals.best([claim("old", ended=True), claim("wrong", "deprecated"), claim("now")])]
check("old and withdrawn facts are left out", names, ["now"])

# Advanced reasoning is never claimed when it cannot be used
real, visuals_key = groq.key, visuals.key
groq.key = lambda name: ""
check("no key: a reason is given", bool(groq.why_not_deep()), True)
groq.key = lambda name: "x"
groq.rest_until[groq.DEEP] = time.monotonic() + 120
check("limit used up: a reason is given", "Try again in 2 min" in groq.why_not_deep(), True)
groq.rest_until.pop(groq.DEEP)
check("free again: no reason", groq.why_not_deep(), "")
groq.key = real

# Only known picture addresses are opened
try:
    visuals.picture("https://example.com/a.jpg")
    check("a foreign picture address is refused", False, True)
except ValueError:
    check("a foreign picture address is refused", True, True)

visuals.key = lambda name: ""
check("without contact details, people are not looked up", visuals.make("Who is Marie Curie?"), {})
found = visuals.make("Compare France and Germany")
check("two countries side by side", [c["title"] for c in found.get("cards", [])], ["France", "Germany"])
check("a small town with a famous name is left out", visuals.make("Where is Atlantis?"), {})
check("a map", visuals.map_picture(31.63, -8.0, 9).shape, (300, 640, 3))
visuals.key = visuals_key

print(f"\n{good}/{total} correct")
sys.exit(good != total)
