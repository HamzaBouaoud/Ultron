"""Visual cards: a picture and verified facts next to the spoken answer.

The facts come from open data, never from the language model. Only the subject of the
question is sent, for example "Marrakesh". If there is no clear match, there is no card.
A missing fact is left out, never guessed.

- Places: Open-Meteo's copy of GeoNames, and a map from OpenStreetMap.
- People, products and other subjects: Wikipedia and Wikidata. Their rules ask every
  program for contact details, so this part stays off until WIKI_CONTACT is in .env.
"""
import io
import math
import re
import threading
from datetime import date
from functools import lru_cache

import av
import httpx
import numpy as np

from service import web
from service.keys import key

WIKI = "https://en.wikipedia.org/w/api.php"
DATA = "https://www.wikidata.org/w/api.php"
TILES = "https://tile.openstreetmap.org"
GEO = "https://geocoding-api.open-meteo.com/v1/search"
NAME = "DesktopVoiceAssistantBot/1.0"
one_at_a_time = threading.Lock()         # Wikimedia allows one request at a time
SECONDS = 6
SUBJECT = r"[^?.!,;:]{2,60}"
START = r"^(?:(?:hey|ok|okay|please|ultron|can you|could you)[\s,]+)*"

# What is asked, and which pattern finds the subject. The first match counts.
COMPARE = [re.compile(START + p + r"\s*[?.!]*$", re.I) for p in (
    rf"compare ({SUBJECT}?) (?:and|with|to|versus|vs) ({SUBJECT})",
    rf"(?:what(?:'s| is| are) )?(?:the )?differences? between ({SUBJECT}?) and ({SUBJECT})",
    rf"({SUBJECT}?) (?:versus|vs) ({SUBJECT})",
)]
SINGLE = [re.compile(START + p + r"\s*[?.!]*$", re.I) for p in (
    rf"who(?:'s| is| was| are| were) ({SUBJECT})",
    rf"where(?:'s| is| are) ({SUBJECT})",
    rf"what(?:'s| is| are| was) ({SUBJECT})",
    rf"(?:tell me (?:more )?about|show me|describe|explain) ({SUBJECT})",
)]
# These questions are about the user, this app or this moment, not about a subject.
PRIVATE = re.compile(r"\b(i|me|my|mine|we|our|us|you|your|yours|ultron|it|its|he|his|she|her|they|their|them|this|that|these|those|here|there"
                     r"|today|tomorrow|yesterday|now|latest|news|weather|time|date|plan|tasks?|password|email|address|phone)\b", re.I)
SMALL = {"the", "a", "an", "of", "in", "on", "and", "for", "city", "country", "company", "person"}

HUMAN, DISAMBIGUATION = "Q5", "Q4167410"
# Wikidata properties to show for each kind, in this order
FACTS = {
    "person": [("P569", "Born"), ("P570", "Died"), ("P106", "Known as"), ("P27", "Citizen of"), ("P166", "Awards")],
    "place": [("P17", "Country"), ("P36", "Capital"), ("P1082", "Population"), ("P2046", "Area"), ("P38", "Currency"), ("P2044", "Height")],
    "thing": [("P176", "Made by"), ("P178", "Developed by"), ("P112", "Founded by"), ("P169", "Chief executive"), ("P159", "Head office"),
              ("P571", "Started"), ("P577", "Released"), ("P1128", "Employees"), ("P2048", "Height"), ("P2067", "Mass"), ("P2141", "Net worth")],
}
UNITS = {"Q712226": "km²", "Q11573": "m", "Q174728": "cm", "Q174789": "mm", "Q828224": "km", "Q11570": "kg", "Q41803": "g", "Q191118": "t",
         "Q3710": "ft", "Q35852": "ha", "Q199": "", "1": ""}


def subjects(question: str) -> list[str]:
    """The one or two things a question is about, or nothing."""
    question = " ".join(question.replace("’", "'").split())
    if len(question) > 160 or re.search(r"\d{6}|@|https?:", question):
        return []
    for pattern in COMPARE:
        if found := pattern.match(question):
            names = [n.strip(" '\"") for n in found.groups()]
            return [] if any(PRIVATE.search(n) for n in names) else names
    for pattern in SINGLE:
        if found := pattern.match(question):
            name = found[1].strip(" '\"")
            # "the capital of Peru" asks for an answer; a card about "capital" would not help.
            if PRIVATE.search(name) or re.search(r"^the \w+ (of|in) |\d+ (times|plus|minus|percent|divided)|[+*/=%]", name, re.I):
                return []
            return [name]
    return []


def wiki_agent() -> dict:
    return {"User-Agent": f"{NAME} ({key('WIKI_CONTACT')}) python-httpx/{httpx.__version__}"}


def get(url: str, **params) -> dict:
    with one_at_a_time:
        reply = web.client.get(url, params={"format": "json", "formatversion": 2, **params}, headers=wiki_agent(), timeout=web.limit(SECONDS))
    reply.raise_for_status()
    return reply.json()


def words(text: str) -> set[str]:
    return {w for w in re.findall(r"\w+", text.lower()) if w not in SMALL}


def page(name: str) -> dict | None:
    """The article with this title, or the first search result if it has all the words."""
    ask = {"action": "query", "redirects": 1, "prop": "extracts|pageimages|pageprops|coordinates|description|info", "inprop": "url",
           "exintro": 1, "explaintext": 1, "exsentences": 2, "piprop": "thumbnail|name", "pithumbsize": 500}
    title = name[0].upper() + name[1:]
    for query in ({"titles": title}, {"generator": "search", "gsrsearch": name, "gsrlimit": 1}):
        reply = get(WIKI, **ask, **query).get("query", {})
        for found in reply.get("pages", []):
            if found.get("missing") or found.get("invalid") or "disambiguation" in found.get("pageprops", {}):
                continue
            known = words(found["title"]) | {w for r in reply.get("redirects", []) for w in words(r["from"])}
            if words(name) and words(name) <= known:
                return found
    return None


def best(claims: list[dict]) -> list[dict]:
    """Statements that hold now: preferred ones first, and nothing that has ended."""
    valid = [c for c in claims if c.get("rank") != "deprecated" and c["mainsnak"].get("snaktype") == "value"]
    current = [c for c in valid if "P582" not in c.get("qualifiers", {})] or valid
    preferred = [c for c in current if c["rank"] == "preferred"]

    def when(claim: dict) -> str:
        dates = claim.get("qualifiers", {}).get("P585", [])
        return dates[0].get("datavalue", {}).get("value", {}).get("time", "") if dates else ""
    return preferred or sorted(current, key=when, reverse=True)


def day(value: dict) -> str:
    """Wikidata also says how exact a date is: 11 is a day, 10 a month, 9 a year."""
    if not (found := re.match(r"([+-])0*(\d+)-(\d\d)-(\d\d)", value["time"])) or value["precision"] < 9:
        return ""
    sign, year, month, number = found.groups()
    era = " BC" if sign == "-" else ""
    if value["precision"] == 9 or month == "00":
        return year + era
    name = date(2000, int(month), 1).strftime("%B")
    return f"{int(number)} {name} {year}{era}" if value["precision"] >= 11 and number != "00" else f"{name} {year}{era}"


def amount(value: dict) -> tuple[str, float] | None:
    unit = UNITS.get(value["unit"].rsplit("/", 1)[-1])
    if unit is None:
        return None             # an unknown unit could mislead
    number = float(value["amount"])
    text = f"{number:,.0f}" if number == int(number) or abs(number) >= 1000 else f"{number:,.2f}".rstrip("0")
    return f"{text} {unit}".strip(), number


def facts(item: str) -> tuple[str, list[dict]]:
    """What kind of thing this is, and its facts: {label, value, number}."""
    claims = get(DATA, action="wbgetentities", ids=item, props="claims")["entities"][item].get("claims", {})
    is_a = {c["mainsnak"].get("datavalue", {}).get("value", {}).get("id") for c in claims.get("P31", [])}
    if DISAMBIGUATION in is_a:
        return "", []
    kind = "person" if HUMAN in is_a else "place" if "P625" in claims and ("P17" in claims or "P1082" in claims) else "thing"
    rows, names = [], set()
    for code, label in FACTS[kind]:
        found = []
        for claim in best(claims.get(code, []))[:3 if code in ("P106", "P112", "P166") else 1]:
            value, sort = claim["mainsnak"]["datavalue"]["value"], claim["mainsnak"]["datavalue"]["type"]
            if sort == "wikibase-entityid":
                found.append({"id": value["id"]})
                names.add(value["id"])
            elif sort == "time" and (text := day(value)):
                found.append({"text": text})
            elif sort == "quantity" and (both := amount(value)):
                found.append({"text": both[0], "number": both[1]})
        if found:
            rows.append((label, found))
    labels = {}
    if names:
        reply = get(DATA, action="wbgetentities", ids="|".join(sorted(names)[:50]), props="labels", languages="en")
        labels = {key: e.get("labels", {}).get("en", {}).get("value", "") for key, e in reply["entities"].items()}
    result = []
    for label, found in rows:
        text = ", ".join(filter(None, (f.get("text") or labels.get(f.get("id"), "") for f in found)))
        if text:
            result.append({"label": label, "value": text[:120], "number": found[0].get("number")})
    return kind, result


@lru_cache(maxsize=64)
def wiki_card(name: str) -> dict | None:
    """Everything for one subject. `picture` and `place` are loaded later by the app."""
    found = page(name)
    if not found:
        return None
    item = found.get("pageprops", {}).get("wikibase_item")
    kind, rows = facts(item) if item else ("thing", [])
    if not kind:
        return None
    where = (found.get("coordinates") or [None])[0] if kind == "place" else None
    thumb = found.get("thumbnail", {}).get("source", "")
    return {
        "kind": kind, "title": found["title"], "note": (found.get("description") or "")[:140],
        "text": (found.get("extract") or "")[:420], "facts": rows,
        "picture": thumb if thumb.startswith("https://upload.wikimedia.org/") else "",
        "picture_page": f"https://en.wikipedia.org/wiki/File:{found['pageimage']}" if thumb and found.get("pageimage") else "",
        "place": {"lat": where["lat"], "lon": where["lon"], "zoom": zoom_for(found.get("description") or "")} if where else None,
        "source": {"name": "Wikipedia and Wikidata", "url": found.get("canonicalurl") or found["fullurl"]},
    }


@lru_cache(maxsize=64)
def place_card(name: str, well_known: bool) -> dict | None:
    """A country or a town. Small towns are left out: they often share a name with something else."""
    reply = web.client.get(GEO, params={"name": name.removeprefix("the "), "count": 5, "language": "en"}, timeout=web.limit(SECONDS))
    reply.raise_for_status()
    for found in reply.json().get("results") or []:
        code, people = found.get("feature_code", ""), found.get("population") or 0
        country = code.startswith("PCL")
        if words(found["name"]) != words(name) or not (country or code.startswith("PPL")) or (not country and people < (300_000 if well_known else 100_000)):
            continue
        rows = [("Country", "" if country else found.get("country", ""), None), ("Region", found.get("admin1", ""), None),
                ("Population", f"{people:,}" if people else "", people),
                ("Height above sea", f"{found['elevation']:,.0f} m" if found.get("elevation") and not country else "", found.get("elevation")),
                ("Time zone", "" if country else (found.get("timezone") or "").replace("_", " "), None)]
        return {
            "kind": "place", "title": found["name"], "note": "Country" if country else f"City in {found.get('country', '')}",
            "text": "", "facts": [{"label": a, "value": b, "number": c} for a, b, c in rows if b], "picture": "", "picture_page": "",
            "place": {"lat": found["latitude"], "lon": found["longitude"], "zoom": 4 if country else 9},
            "source": {"name": "GeoNames, through Open-Meteo", "url": f"https://www.geonames.org/{found['id']}"},
        }
    return None


def make(question: str) -> dict:
    """The card for a question: {} if there is none, one subject, or two side by side."""
    names = subjects(question)
    if key("WIKI_CONTACT"):
        cards = [wiki_card(n) for n in names]
    elif len(names) == 2 or re.search(r"\bwhere\b", question, re.I):
        cards = [place_card(n, len(names) == 2) for n in names]
    else:
        cards = []
    if not cards or None in cards or (len(cards) == 2 and cards[0]["title"] == cards[1]["title"]):
        return {}
    return {"type": "comparison" if len(cards) == 2 else "subject", "cards": cards}


def picture(url: str) -> bytes:
    if not url.startswith("https://upload.wikimedia.org/"):
        raise ValueError("Only pictures from Wikimedia are loaded.")
    with one_at_a_time:
        reply = web.client.get(url, headers=wiki_agent(), timeout=web.limit(SECONDS))
    reply.raise_for_status()
    return reply.content


def zoom_for(kind_text: str) -> int:
    """How close to look: a country from far away, a building from near."""
    text = kind_text.lower()
    for close, names in ((4, ("country", "sovereign", "kingdom", "republic", "continent", "ocean", "desert")),
                         (6, ("region", "state", "province", "mountain range", "island", "sea", "river", "lake")),
                         (14, ("tower", "building", "museum", "monument", "stadium", "bridge", "mosque", "church", "temple", "palace", "landmark", "park"))):
        if any(n in text for n in names):
            return close
    return 10


@lru_cache(maxsize=128)
def tile(zoom: int, x: int, y: int) -> bytes:
    reply = web.client.get(f"{TILES}/{zoom}/{x}/{y}.png", headers={"User-Agent": NAME}, timeout=web.limit(SECONDS))
    reply.raise_for_status()
    return reply.content


def pixels_of(png: bytes) -> np.ndarray:
    with av.open(io.BytesIO(png), format="png_pipe") as file:
        return next(file.decode(video=0)).to_ndarray(format="rgb24")


def map_picture(lat: float, lon: float, zoom: int, width: int = 640, height: int = 300) -> np.ndarray:
    """A piece of OpenStreetMap with a mark in the middle."""
    if not (-85 <= lat <= 85 and -180 <= lon <= 180 and 2 <= zoom <= 15):
        raise ValueError("This place is not on the map.")
    size = 256 * 2 ** zoom
    x = (lon + 180) / 360 * size
    y = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * size
    left, top = int(x - width / 2), int(min(max(y - height / 2, 0), size - height))
    whole = np.zeros((height, width, 3), np.uint8)
    for row in range(top // 256, (top + height - 1) // 256 + 1):
        for column in range(left // 256, (left + width - 1) // 256 + 1):
            pixels = pixels_of(tile(zoom, column % 2 ** zoom, row))
            up, across = row * 256 - top, column * 256 - left
            y0, x0 = max(up, 0), max(across, 0)
            y1, x1 = min(up + 256, height), min(across + 256, width)
            whole[y0:y1, x0:x1] = pixels[y0 - up:y1 - up, x0 - across:x1 - across]
    # The mark: a white ring with a red middle
    ys, xs = np.ogrid[:height, :width]
    far = np.hypot(ys - (y - top), xs - (x - left))
    whole[far < 11] = (255, 255, 255)
    whole[far < 8] = (224, 40, 20)
    return whole
