"""Ultron's local service. n8n calls it for tools that need more than one step.

Run: .venv\\Scripts\\python.exe -m uvicorn service.app:app --port 8765
It listens on 127.0.0.1 only, so other computers cannot reach it.
"""
import asyncio
import base64
import os
import sys
import threading
import time
from contextlib import asynccontextmanager
from datetime import datetime
from functools import lru_cache
from itertools import chain
from pathlib import Path
from typing import Literal

import httpx
import numpy as np
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

# The numbered folders are not normal package names, so add them to the search path.
for folder in ("02_speech_to_text", "04_rag", "05_text_to_speech", "06_vision", "08_enhancements"):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / folder))
import documents as writer  # noqa: E402
import fish  # noqa: E402
import handoff  # noqa: E402
import images  # noqa: E402
import listener  # noqa: E402
import look  # noqa: E402
import phone  # noqa: E402
import plan  # noqa: E402
import rag  # noqa: E402
import research  # noqa: E402
import skills  # noqa: E402
import stt  # noqa: E402
import visuals  # noqa: E402

from service import file_text, groq, web  # noqa: E402
from service.keys import key  # noqa: E402

weather_cache: dict[str, tuple[float, dict]] = {}
CACHE_SECONDS = 600


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Load Whisper, the listener and the document search in the background, so the first question is not slow."""
    def warm_up():
        for name, load in (("Whisper", stt.get_model), ("listener", get_listener), ("Document search", lambda: rag.search("Ultron"))):
            try:
                load()
            except Exception as problem:  # the rest of the service still works
                print(f"{name} did not load: {problem}", flush=True)
    threading.Thread(target=warm_up, daemon=True).start()
    yield


app = FastAPI(title="Ultron local service", lifespan=lifespan)

# Open-Meteo weather codes, reduced to words that sound natural when spoken.
WEATHER = {
    0: "clear sky", 1: "mostly clear", 2: "partly cloudy", 3: "overcast",
    45: "fog", 48: "freezing fog", 51: "light drizzle", 53: "drizzle", 55: "heavy drizzle",
    56: "freezing drizzle", 57: "freezing drizzle", 61: "light rain", 63: "rain",
    65: "heavy rain", 66: "freezing rain", 67: "freezing rain", 71: "light snow",
    73: "snow", 75: "heavy snow", 77: "snow grains", 80: "light showers", 81: "showers",
    82: "violent showers", 85: "snow showers", 86: "heavy snow showers",
    95: "thunderstorm", 96: "thunderstorm with hail", 99: "thunderstorm with hail",
}


def get_json(url: str, params: dict) -> dict:
    """GET with three short tries, because one hanging request should not stall a reply."""
    for attempt in range(3):
        try:
            response = web.client.get(url, params=params, timeout=web.limit(3))
            response.raise_for_status()
            return response.json()
        except httpx.HTTPError:
            if attempt == 2:
                raise


@app.get("/health")
def health():
    """Also says why an online service is not in use, so the app can show it."""
    checks = (("GROQ_API_KEY", "Groq key is missing"), ("FISH_API_KEY", "Fish Audio key is missing"),
              ("FISH_MODEL_ID", "Fish Audio model ID is missing"))
    missing = [text for name, text in checks if not key(name)]
    now = [s.problem for s in (groq, fish) if web.still_true(s.problem, s.failed_at)]
    return {"status": "ok", "problems": list(dict.fromkeys(missing + now))}


GROQ_LONGEST = 16


class Reasoning(BaseModel):
    on: bool


@app.get("/reasoning")
def reasoning():
    """What really answered last. The app says "advanced" only if this is true."""
    return {"on": groq.advanced, "reason": groq.why_not_deep(), "last": groq.last}


@app.post("/reasoning")
def set_reasoning(wish: Reasoning):
    """Advanced reasoning is switched on only if the large model can be used now."""
    groq.advanced = wish.on and not groq.why_not_deep()
    groq.last.update(model="", deep=False)
    return reasoning()


@app.get("/visual")
def visual(question: str):
    """A picture card for the question, made from open data. It may be missing, never wrong on purpose."""
    try:
        return visuals.make(question)
    except (httpx.HTTPError, ValueError, KeyError, TypeError, IndexError) as problem:
        print(f"No visual: {type(problem).__name__}", flush=True)
        return {}


@app.get("/visual/picture")
def visual_picture(url: str):
    try:
        return {"image_id": images.add(visuals.picture(url))}
    except (httpx.HTTPError, ValueError):
        return {"image_id": None}


@app.get("/visual/map")
def visual_map(lat: float, lon: float, zoom: int):
    try:
        return Response(images.encode(visuals.map_picture(lat, lon, zoom)), media_type="image/jpeg")
    except (httpx.HTTPError, ValueError, OSError) as problem:
        raise HTTPException(503, "The map cannot be reached right now.") from problem


@app.post("/groq/chat/completions")
async def groq_relay(request: Request):
    """n8n's calls to Groq. The key is added here, so n8n never holds it."""
    call = await request.json()
    try:
        # The limits inside groq.py are per step. This one covers everything.
        return await asyncio.wait_for(run_in_threadpool(groq.chat, call), GROQ_LONGEST)
    except (groq.Failed, asyncio.TimeoutError) as problem:
        reason = str(problem) or "too slow"
        print(f"Groq failed: {reason}", flush=True)
        # Status 400 tells n8n not to retry, so it moves to the local model.
        return JSONResponse({"error": {"message": f"Groq failed: {reason}", "type": "unavailable", "code": "unavailable"}}, 400)


@app.get("/tools/weather")
def weather(city: str):
    """Current weather plus today's and tomorrow's forecast, kept for 10 minutes."""
    key = city.strip().lower()
    cached = weather_cache.get(key)
    if cached and time.monotonic() - cached[0] < CACHE_SECONDS:
        return cached[1]
    try:
        places = get_json(
            "https://geocoding-api.open-meteo.com/v1/search", {"name": city, "count": 1}
        ).get("results")
        if not places:
            return {"error": f"No city called {city} was found."}
        place = places[0]
        data = get_json(
            "https://api.open-meteo.com/v1/forecast",
            {
                "latitude": place["latitude"],
                "longitude": place["longitude"],
                "current": "temperature_2m,weather_code,wind_speed_10m",
                "daily": "weather_code,temperature_2m_max,temperature_2m_min,"
                         "precipitation_probability_max",
                "forecast_days": 2,
                "timezone": "auto",
            },
        )
    except httpx.HTTPError:
        return {"error": "The weather service cannot be reached right now."}

    def day(i: int) -> dict:
        d = data["daily"]
        return {
            "date": d["time"][i],
            "sky": WEATHER.get(d["weather_code"][i], "unknown"),
            "min_c": d["temperature_2m_min"][i],
            "max_c": d["temperature_2m_max"][i],
            "rain_chance_percent": d["precipitation_probability_max"][i],
        }

    now = data["current"]
    report = {
        "city": place["name"],
        "country": place.get("country", ""),
        "now": {
            "temperature_c": now["temperature_2m"],
            "sky": WEATHER.get(now["weather_code"], "unknown"),
            "wind_kmh": now["wind_speed_10m"],
        },
        "today": day(0),
        "tomorrow": day(1),
    }
    weather_cache[key] = (time.monotonic(), report)
    return report


@app.get("/tools/documents")
def documents(query: str):
    """Search Ultron's own documents. An empty result is a clear "not found"."""
    try:
        hits = rag.search(query)
    except httpx.HTTPError:
        return {"error": "Document search is not available. Ollama may not be running."}
    if not hits:
        return {"found": False, "note": "The documents contain nothing about this."}
    return {
        "found": True,
        "note": "These are the closest passages. They may not contain the answer.",
        "passages": [{k: h[k] for k in ("document", "section", "text", "score")} for h in hits],
    }


@app.get("/documents/check")
def documents_check(query: str):
    """For the local model: search first, and decide in advance whether to refuse."""
    try:
        return rag.check(query)
    except (httpx.HTTPError, ValueError, KeyError) as problem:
        print(f"Document check failed: {type(problem).__name__}", flush=True)
        return {"refuse": False, "passages": []}


class NewTask(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    due: str = Field(default="", max_length=100)


@app.post("/tools/tasks")
def save_task(task: NewTask):
    """The model's tool. A time in the user's words, such as "tomorrow at 9", sets a reminder."""
    title = task.title.strip()
    if not title:
        raise HTTPException(422, "The task needs a title.")
    item = plan.add_from_words(title, task.due.strip())
    at = plan.moment(item)
    return {"saved": {k: item[k] for k in ("id", "title", "due")},
            "reminder": plan.spoken(at, True, datetime.now()) if at else "none, because no clear future time was given"}


@app.get("/tools/tasks")
def list_tasks():
    tasks = [{"title": t["title"], "when": t["at"] or t["due"] or "no date", "late": t["late"]} for t in plan.overview() if not t["done"]]
    return {"count": len(tasks), "tasks": tasks}


class Sentence(BaseModel):
    message: str = Field(max_length=4000)


@app.post("/plan/quick")
def plan_quick(sentence: Sentence):
    """Plain sentences that need no brain: tasks, documents and new abilities. Or null."""
    if wish := skills.wanted(sentence.message):
        return {"upgrade": wish}
    if document := writer.wanted(sentence.message):
        return {"document": document}
    answer = plan.quick(sentence.message)
    if answer and answer.startswith("I will call your phone") and phone.missing():
        answer = answer.replace("call your phone", "remind you").replace(" Keep this PC on and me open.", " I cannot call your phone yet, because no Twilio account is set up.")
    return {"answer": answer} if answer else None


@app.get("/plan")
def plan_overview():
    return plan.overview()


@app.get("/plan/due")
def plan_due(away: bool = False, stopped: bool = False):
    """Reminders for now. If the user is away and wants it, the phone rings too, once."""
    rows = plan.due()
    for task in rows:
        if stopped or task.get("called") or not (task.get("call") or (away and phone.state()["away"])):
            continue
        plan.change(task["id"], "called")
        try:
            phone.call(f"This is Ultron. You asked me to remind you: {task['title']}.")
            task["phone"] = "I called your phone."
        except phone.Failed as why:
            task["phone"] = str(why)
    return rows


@app.get("/phone")
def phone_info():
    return phone.info()


class Away(BaseModel):
    on: bool


@app.post("/phone/away")
def phone_away(choice: Away):
    phone.set_away(choice.on)
    return phone.info()


@app.post("/phone/test")
def phone_test():
    try:
        phone.call("This is Ultron. Your phone calls are working.")
    except phone.Failed as why:
        raise HTTPException(502, str(why))
    return phone.info()


class Document(BaseModel):
    kind: Literal["pdf", "docx", "txt"]
    request: str = Field(min_length=3, max_length=1500)
    web: bool = False
    talk: str = Field(default="", max_length=12000)


@app.post("/documents/write")
def documents_write(wish: Document):
    """Only the text. The app makes the file, after its permission check."""
    try:
        made = writer.write(wish.request, wish.talk, wish.web, local=False)
    except writer.Failed as why:
        raise HTTPException(502, str(why))
    if wish.kind == "docx":
        made["data"] = base64.b64encode(writer.docx(made["title"], made["blocks"])).decode()
    elif wish.kind == "txt":
        made["data"] = base64.b64encode(writer.plain(made["title"], made["blocks"]).encode("utf-8-sig")).decode()
    return made


class Wish(BaseModel):
    wish: str = Field(min_length=4, max_length=400)


def for_people(work):
    try:
        return work()
    except skills.Failed as why:
        raise HTTPException(502, str(why))


@app.get("/skills")
def skills_list():
    return [{k: s[k] for k in ("name", "description", "input", "sites", "added")} for s in skills.load()]


@app.post("/skills/build")
def skills_build(wish: Wish):
    return for_people(lambda: skills.build(wish.wish))


@app.post("/skills/install/{draft}")
def skills_install(draft: str):
    skill = for_people(lambda: skills.install(draft))
    return {"name": skill["name"]}


@app.delete("/skills/{name}")
def skills_remove(name: str):
    return {"removed": skills.remove(name)}


class UseSkill(BaseModel):
    name: str = Field(max_length=60)
    input: str = Field(default="", max_length=2000)


@app.post("/tools/skill")
def skill_use(call: UseSkill):
    """The model's tool: run an ability that the user installed."""
    try:
        return {"result": skills.use(call.name, call.input)}
    except skills.Failed as why:
        return {"error": str(why)}


class Change(BaseModel):
    change: Literal["done", "open", "told", "later", "cancelled"]


@app.post("/plan/{number}")
def plan_change(number: int, change: Change):
    if not (item := plan.change(number, change.change)):
        raise HTTPException(404, "That task no longer exists.")
    return item


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=400)
    last: str = Field(default="", max_length=800)  # the exchange before, to understand "it"


@app.post("/tools/web")
def web_search(request: Question):
    """The model's tool for things that are new, or that need sources."""
    try:
        return research.search(request.question, request.last)
    except research.Failed as reason:
        return {"error": str(reason)}


@app.get("/web/picture")
def web_picture(url: str):
    """The picture of a page that was used as a source, or nothing. It is only decoration."""
    try:
        return {"image_id": images.add(research.picture(url))}
    except (research.Failed, images.ImageProblem, httpx.HTTPError, OSError, ValueError):
        return {"image_id": None}


class Speech(BaseModel):
    text: str = Field(min_length=1, max_length=8000)


@app.post("/speech/stream")
def speech_stream(speech: Speech):
    """Raw 16-bit sound, 44,100 samples per second. The app plays it while it arrives.

    There is one voice only. If Fish Audio does not answer, Ultron stays silent and the
    app says why. An empty reply means there was nothing to say.
    """
    sound = fish.stream(speech.text)
    try:
        first = next(sound, None)  # wait for the first sound, so a failure still gets an error
    except fish.Failed as reason:
        print(f"Fish Audio failed: {reason}", flush=True)
        raise HTTPException(503, f"I cannot speak right now: {fish.problem}. The answer is still on the screen.")
    pieces = [] if first is None else chain([first], sound)
    return StreamingResponse(((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes() for x in pieces),
                             media_type="application/octet-stream")


async def body(request: Request, limit: int, too_large: str) -> bytes:
    """Read the request body, but stop as soon as it passes the limit."""
    data = bytearray()
    async for part in request.stream():
        data += part
        if len(data) > limit:
            raise HTTPException(413, too_large)
    return bytes(data)


@lru_cache(maxsize=1)
def get_listener() -> listener.Listener:
    return listener.Listener()


@app.post("/listen")
async def listen(request: Request, mode: Literal["wake", "command", "talking"], take: str):
    """A short piece of sound: 16-bit samples, 16,000 per second. Kept in memory only."""
    sound = await body(request, 2 * 1024 * 1024, "The piece of sound is too long.")
    if len(sound) % 2:
        raise HTTPException(422, "The sound is damaged.")
    return {"event": await run_in_threadpool(lambda: get_listener().feed(mode, take, sound))}


class Finish(BaseModel):
    how: Literal["button", "wake", "speech"]
    speaking: str = Field(default="", max_length=8000)


@app.post("/listen/words")
def listen_words(finish: Finish):
    """The words so far, while the user is still speaking."""
    return {"text": get_listener().words(finish.how, finish.speaking)}


@app.post("/listen/finish")
def listen_finish(finish: Finish):
    """Turn the question that was just spoken into text."""
    return get_listener().finish(finish.how, finish.speaking)


@app.post("/files/text")
async def text_of_file(request: Request, name: str):
    """The app reads the allowed file and sends its bytes here. Nothing is saved."""
    data = await body(request, 10 * 1024 * 1024, "The file is larger than 10 MB.")
    try:
        return await run_in_threadpool(file_text.read, name, data)
    except file_text.FileProblem as problem:
        raise HTTPException(422, str(problem))


@app.post("/images")
async def add_image(request: Request):
    """The app sends the chosen file as the request body and gets an id for n8n."""
    data = await body(request, images.MAX_BYTES, "The image is larger than 10 MB.")
    try:
        return {"image_id": await run_in_threadpool(images.add, data)}
    except images.ImageProblem as problem:
        raise HTTPException(422, str(problem))


@app.get("/images/{image_id}")
def get_image(image_id: str):
    """n8n loads the prepared image here and passes it to the model."""
    if (data := images.get(image_id)) is None:
        raise HTTPException(404, "The image is no longer available.")
    return Response(data, media_type="image/jpeg")


@app.delete("/images/{image_id}", status_code=204)
def remove_image(image_id: str):
    images.remove(image_id)


@app.get("/images/{image_id}/look")
def look_at_image(image_id: str, question: str):
    """For the local model: report what is in the image, without answering yet."""
    data = get_image(image_id).body
    try:
        return look.look(data, question)
    except (httpx.HTTPError, ValueError, KeyError) as problem:
        print(f"Looking at the image failed: {type(problem).__name__}", flush=True)
        return {"description": "The image could not be analysed.", "visible_text": ""}


class Exchange(BaseModel):
    you: str = Field(max_length=4000)
    ultron: str = Field(max_length=8000)


class Handoff(BaseModel):
    reason: Literal["asked", "frustrated", "emergency", "risk"]
    exchanges: list[Exchange] = Field(min_length=1, max_length=50)


@app.post("/handoff")
def save_handoff(request: Handoff):
    """The user pressed the button: write the note and save it on this PC."""
    try:
        return handoff.write(request.reason, [e.model_dump() for e in request.exchanges])
    except OSError:
        raise HTTPException(500, "I could not save the note. Check that the disk is not full.")
