"""The day plan: tasks, reminders and the plain sentences that change them, without any AI.

"Remind me at 6 to call Sam" is understood by rules, so it is instant, free and always
the same. A sentence the rules do not know returns None and goes to the language model,
which can use the save_task tool. Everything is kept in storage/tasks.json on this PC.
"""
import json
import re
import threading
from datetime import datetime, timedelta
from pathlib import Path

FILE = Path(__file__).resolve().parent.parent / "storage" / "tasks.json"
MORNING = 9                      # "on Friday" without a time
lock = threading.Lock()

DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
PARTS = {"morning": 9, "afternoon": 15, "evening": 19, "night": 21, "tonight": 20, "noon": 12, "midday": 12}
NUMBERS = {w: i for i, w in enumerate("one two three four five six seven eight nine ten eleven twelve".split(), 1)}
NUMBERS |= {"a": 1, "an": 1, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40, "forty-five": 45, "sixty": 60, "ninety": 90}
N = r"\d{1,4}|" + "|".join(sorted(NUMBERS, key=len, reverse=True))
MONTH = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*"

SPAN = re.compile(rf"\b(?:in|after|for)\s+(?:(half an hour)|({N})(\s+and a half)?\s*-?\s*(second|sec|minute|min|hour|hr|day|week)s?(?:\s+and\s+({N})\s+minutes?)?)\b", re.I)
SHORT_SPAN = re.compile(rf"^\s*({N})()\s*-?\s*(second|sec|minute|min|hour|hr)s?\b", re.I)
NAMED_DAY = re.compile(r"\b(?:(?:on|by|for|before|this|next|until)\s+)*(day after tomorrow|today|tonight|tomorrow|" + "|".join(DAYS) + r")(?:\s+(morning|afternoon|evening|night))?\b", re.I)
DATE = re.compile(rf"\b(?:(?:on|by|for)\s+)?(?:the\s+)?(?:(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?{MONTH}|{MONTH}\s+(\d{{1,2}})(?:st|nd|rd|th)?)\b", re.I)
PART = re.compile(r"\b(?:(?:in|at|this|by)\s+)+(?:the\s+)?(morning|afternoon|evening|night|noon|midday|midnight)\b", re.I)
CLOCK = re.compile(rf"\b(?:(?:at|by|for|around)\s+)?(\d{{1,2}})(?:[:.](\d{{2}}))?\s*(am|pm|a\.m\.?|p\.m\.?)(?!\w)"
                   rf"|\b(?:at|by|for|around)\s+(\d{{1,2}}|{'|'.join(list(NUMBERS)[:12])})(?:[:.](\d{{2}}))?(?:\s*o'?clock)?\b(?!\s*(?:\w+s\b|%|percent))"
                   rf"|\b()(\d{{1,2}}):(\d{{2}})\b", re.I)


class Past(Exception):
    pass


def number(text: str) -> int:
    return int(text) if text.isdigit() else NUMBERS[text.lower()]


def when(text: str, now: datetime) -> tuple[datetime | None, bool, str]:
    """The moment named in the text, whether it had a clock time, and the text without it."""
    try:
        exact = datetime.fromisoformat(text.strip())
        return exact.replace(tzinfo=None), len(text.strip()) > 10, ""
    except ValueError:
        pass
    if found := SPAN.search(text) or SHORT_SPAN.search(text):
        groups = found.groups()
        if groups[0] and "half" in groups[0].lower():
            length = timedelta(minutes=30)
        else:
            amount, half, unit = (groups[1], groups[2], groups[3]) if len(groups) == 5 else groups
            seconds = {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}[unit[0].lower()]
            length = timedelta(seconds=number(amount) * seconds + (seconds / 2 if half else 0))
            if len(groups) == 5 and groups[4]:
                length += timedelta(minutes=number(groups[4]))
        return now + length, True, cut(text, found)

    day, part = None, None
    if found := DATE.search(text):
        number_, month = (found[1], found[2]) if found[1] else (found[4], found[3])
        month = MONTHS.index(month[:3].lower()) + 1
        try:
            day = datetime(now.year, month, int(number_))
            if day.date() < now.date():
                day = day.replace(year=now.year + 1)
        except ValueError:
            raise Past("That date does not exist.")
        text = cut(text, found)
    elif found := NAMED_DAY.search(text):
        name, part = found[1].lower(), (found[2] or "").lower() or None
        if name == "tonight":
            name, part = "today", "tonight"
        if name in DAYS:
            ahead = (DAYS.index(name) - now.weekday()) % 7 or 7
        else:
            ahead = {"today": 0, "tomorrow": 1, "day after tomorrow": 2}[name]
        day = datetime(now.year, now.month, now.day) + timedelta(days=ahead)
        text = cut(text, found)
    clock = CLOCK.search(text)
    if clock:
        text = cut(text, clock)
    if found := PART.search(text):
        part = found[1].lower()
        text = cut(text, found)

    if clock:
        g = clock.groups()
        half = (g[2] or "").lower().replace(".", "")
        if g[0]:
            hour, minute = int(g[0]), int(g[1] or 0)
        elif g[3]:
            hour, minute = number(g[3]), int(g[4] or 0)
        else:
            hour, minute = int(g[6]), int(g[7])
        if hour > 23 or minute > 59 or (half and not 1 <= hour <= 12):
            raise Past("That time does not exist.")
        if half:
            hour = hour % 12 + (12 if half == "pm" else 0)
        elif part in ("afternoon", "evening", "night", "tonight") and hour < 12:
            hour += 12
        elif 1 <= hour <= 12 and part != "morning":
            # "at 6" can mean two times. Take the next one that is still to come.
            base = day or datetime(now.year, now.month, now.day)
            if base.date() == now.date():
                options = [base + timedelta(hours=h, minutes=minute) for h in (hour % 12, hour % 12 + 12)]
                later = [o for o in options if o > now]
                if later:
                    return later[0], True, text
                if day is None:
                    return options[0] + timedelta(days=1), True, text
            elif hour < 7:
                hour += 12
        moment = (day or datetime(now.year, now.month, now.day)) + timedelta(hours=hour, minutes=minute)
        if moment <= now and day is None:
            moment += timedelta(days=1)
        return moment, True, text
    if part == "midnight":
        return (day or datetime(now.year, now.month, now.day)) + timedelta(days=1), True, text
    if part:
        moment = (day or datetime(now.year, now.month, now.day)) + timedelta(hours=PARTS[part])
        if moment <= now and day is None:
            moment += timedelta(days=1)
        return moment, True, text
    if day:
        return day + timedelta(hours=MORNING), False, text
    return None, False, text


def cut(text: str, found: re.Match) -> str:
    return re.sub(r"\s+", " ", text[:found.start()] + " " + text[found.end():]).strip()


# ---------- The list ----------

def load() -> list[dict]:
    return json.loads(FILE.read_text("utf-8")) if FILE.exists() else []


def store(tasks: list[dict]) -> None:
    FILE.parent.mkdir(exist_ok=True)
    temporary = FILE.with_suffix(".tmp")  # a crash cannot leave half a file
    temporary.write_text(json.dumps(tasks, indent=2, ensure_ascii=False), "utf-8")
    temporary.replace(FILE)


def add(title: str, due: str = "", at: datetime | None = None, timed: bool = True, remind: bool = True, call: bool = False) -> dict:
    with lock:
        tasks = load()
        item = {
            "id": max((t["id"] for t in tasks), default=0) + 1, "title": title, "due": due,
            "at": at.isoformat(timespec="seconds") if at else None, "timed": bool(at and timed),
            "remind": bool(at and remind), "told": False, "state": "open", "call": call,
            "created": datetime.now().isoformat(timespec="seconds"),
        }
        store([*tasks, item])
    return item


def add_from_words(title: str, due: str) -> dict:
    """For the save_task tool: the model passes the user's own words for the time."""
    now = datetime.now()
    try:
        at, timed, _ = when(due, now) if due else (None, False, "")
        if at is None and due:
            at, timed, _ = when("at " + due, now)
    except Past:
        at, timed = None, False
    return add(title, due, at if at and at > now else None, timed)


def change(number_: int, what: str) -> dict | None:
    """what: done, open, told, called, later (remind again in 10 minutes) or cancelled."""
    with lock:
        tasks = load()
        item = next((t for t in tasks if t["id"] == number_), None)
        if not item:
            return None
        if what in ("told", "called"):
            item[what] = True
        elif what == "later":
            item.update(at=(datetime.now() + timedelta(minutes=10)).isoformat(timespec="seconds"), timed=True, remind=True, told=False, state="open", called=False)
        else:
            item["state"] = what
        store(tasks)
    return item


def moment(task: dict) -> datetime | None:
    return datetime.fromisoformat(task["at"]) if task.get("at") else None


def is_open(task: dict) -> bool:
    return task.get("state", "open") == "open"


def due(now: datetime | None = None) -> list[dict]:
    now = now or datetime.now()
    return [{**t, "late": (now - moment(t)).total_seconds() > 120} for t in load()
            if is_open(t) and t.get("remind") and not t.get("told") and moment(t) and moment(t) <= now]


def overview(now: datetime | None = None) -> list[dict]:
    """For the panel: what is late or today, then what comes later, then what has no date."""
    now = now or datetime.now()
    rows = []
    for t in load():
        at, state = moment(t), t.get("state", "open")
        if state == "cancelled" or (state == "done" and (not at or at.date() != now.date())):
            continue
        group = "someday" if not at else "today" if at.date() <= now.date() else "later"
        rows.append({"id": t["id"], "title": t["title"], "at": t.get("at"), "timed": t.get("timed", False), "due": t.get("due", ""),
                     "done": state == "done", "late": bool(at and at < now and state == "open"), "group": group})
    order = {"today": 0, "later": 1, "someday": 2}
    return sorted(rows, key=lambda r: (order[r["group"]], r["at"] or "", r["id"]))


# ---------- Speaking about it ----------

def clock(at: datetime) -> str:
    return at.strftime("%H:%M")


def spoken(at: datetime, timed: bool, now: datetime) -> str:
    days = (at.date() - now.date()).days
    day = "today" if days == 0 else "tomorrow" if days == 1 else f"on {at:%A}" if 1 < days < 7 else f"on {at.day} {at:%B}"
    return f"{day} at {clock(at)}" if timed else day


def listed(parts: list[str]) -> str:
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]


REMIND = re.compile(r"^(?:remind me|(?:call|phone|ring) me(?= (?:at|in|on|tomorrow|tonight|to )\b)|set (?:me )?(?:a |an )?(?:new )?(?:reminder|alarm|timer)|wake me(?: up)?)\b\s*(.*)$", re.I)
ADD = re.compile(r"^(?:add|create|save|make|note)(?: down)?(?: me)?(?: a| an)?(?: new)? (?:task|to-?do)s?\b\s*:?\s*(.+)$", re.I)
PLAN = re.compile(r"^(?:what(?:'s| is| are)|show(?: me)?|tell me|read(?: me)?|list|do i have|what do i have)\s+(?:anything |any )?"
                  r"(?:(?:my|the|planned|on my) )?(?:(plan|agenda|schedule|day|tasks?|reminders?|to-?do(?: list)?|task list|day plan)\s*)?"
                  r"(?:(?:for|on|planned|due|left)\s*)*(today|tomorrow|this week)?$", re.I)
DONE = re.compile(r"^(?:i(?:'ve| have)? (?:finished|completed|done|did)|mark|check off|tick off|complete)\s+(.+?)(?:\s+as)?(?:\s+(?:done|finished|complete|completed))?$", re.I)
CANCEL = re.compile(r"^(?:cancel|delete|remove|forget)\s+(?:the |my )?(?:(?:reminder|task|alarm|timer|to-?do)\b\s*(?:to|for|about|called)?\s*(.*)|(.+?)\s+(?:reminder|task))$", re.I)
REPEAT = re.compile(r"\b(every|each)\s+(day|week|month|morning|evening|night|hour|" + "|".join(DAYS) + r")|\b(daily|weekly)\b", re.I)
POLITE = re.compile(r"^(?:(?:hey|ok|okay|ultron|please|can you|could you|would you)[\s,]+)+|[\s,]+(?:please|ultron|thanks)$", re.I)
SMALL = {"the", "a", "an", "to", "my", "for", "of", "at", "task", "reminder"}


def match(words: str, tasks: list[dict]) -> list[dict]:
    """The open tasks that contain all the important words."""
    wanted = set(re.findall(r"\w+", words.lower())) - SMALL
    return [t for t in tasks if wanted and wanted <= set(re.findall(r"\w+", t["title"].lower()))]


def quick(message: str, now: datetime | None = None) -> str | None:
    """Answer a plain sentence about tasks, or return None if it is about something else."""
    now = now or datetime.now()
    text = message.strip().replace("’", "'")
    while (shorter := POLITE.sub("", text.strip(" .!?"))) != text:
        text = shorter
    if len(text) > 250:
        return None
    remind, new = REMIND.match(text), ADD.match(text)
    if remind or new:
        if REPEAT.search(text):
            return "I cannot repeat a reminder yet. Give me one time, and I will remind you once."
        try:
            at, timed, title = when((remind or new)[1], now)
        except Past as why:
            return str(why)
        title = re.sub(r"^(?:(?:to|that|about|for|called|me|i (?:have|need) to)\b[\s:,]*)+|[\s,:]+$|\s+(?:to|at|on|by|for)$", "", title.strip(" ,:"), flags=re.I).strip()
        if remind and not at:
            return "Tell me when, too. For example: remind me at 6 to call Sam."
        if new and not title:
            return None
        if at and at <= now:
            return f"{spoken(at, timed, now).capitalize()} has already passed. Give me a later time."
        title = title or ("Timer" if "timer" in text.lower() else "Wake up" if re.search("alarm|wake", text, re.I) else "Reminder")
        title = title[0].upper() + title[1:200]
        phone = bool(re.match(r"(?:call|phone|ring) me\b", text, re.I) or re.search(r"\b(?:call|phone|ring) (?:me|my phone)$", text, re.I))
        add(re.sub(r"\s*(?:and|by)? ?(?:call|phone|ring) (?:me|my phone)$", "", title, flags=re.I) or "Reminder", "", at, timed, call=phone)
        if not at:
            return f"Saved to your tasks: {title}."
        near = (at - now).total_seconds()
        if near < 3600 and SPAN.search(text) or SHORT_SPAN.search((remind or new)[1]):
            count, unit = (round(near / 60), "minute") if near >= 60 else (round(near), "second")
            lead = f"in {count} {unit}{'' if count == 1 else 's'}"
        else:
            lead = spoken(at, True, now)
        if phone:
            return f"I will call your phone {lead}: {title}. Keep this PC on and me open."
        return f"I will remind you {lead}: {title}." if remind else f"Saved for {spoken(at, timed, now).removeprefix('on ')}: {title}."
    if (asked := PLAN.match(text)) and (asked[1] or asked[2]):
        return tell(asked[2], asked[1], now)
    tasks = [t for t in load() if is_open(t)]
    if found := DONE.match(text):
        hits = match(found[1], tasks)
        if len(hits) == 1:
            change(hits[0]["id"], "done")
            return f"Done: {hits[0]['title']}."
        return f"Which one do you mean: {listed([t['title'] for t in hits[:4]])}?" if hits else None
    if found := CANCEL.match(text):
        hits = match(found[1] or found[2] or "", tasks) if (found[1] or found[2]) else tasks[-1:]
        if len(hits) == 1:
            change(hits[0]["id"], "cancelled")
            return f"Cancelled: {hits[0]['title']}."
        return f"Which one do you mean: {listed([t['title'] for t in hits[:4]])}?" if hits else "I have no open task like that."
    return None


def tell(span: str | None, noun: str | None, now: datetime) -> str:
    span = (span or "").lower()
    everything = not span and (noun or "").lower().startswith(("task", "to", "reminder"))
    rows = [r for r in overview(now) if not r["done"]]
    last = now.date() + timedelta(days={"": 0, "today": 0, "tomorrow": 1, "this week": 6 - now.weekday()}[span])
    first = last if span == "tomorrow" else None
    chosen = []
    for r in rows:
        at = datetime.fromisoformat(r["at"]) if r["at"] else None
        if everything or (at and at.date() <= last and (first is None or at.date() == first)):
            chosen.append((r, at))
    name = {"": "today", "today": "today", "tomorrow": "tomorrow", "this week": "this week"}[span]
    loose = sum(1 for r in rows if not r["at"])
    if not chosen:
        extra = f" You have {loose} {'task' if loose == 1 else 'tasks'} without a date." if loose and not everything else ""
        return ("Your task list is empty." if everything else f"You have nothing planned for {name}.") + extra
    said = []
    for r, at in chosen[:6]:
        time = f", {'late, ' if r['late'] else ''}{spoken(at, r['timed'], now)}" if at and (everything or at.date() != last or r["late"]) else f" at {clock(at)}" if at and r["timed"] else ""
        said.append(r["title"] + time)
    count = f"{len(chosen)} {'thing' if len(chosen) == 1 else 'things'}"
    more = f" And {len(chosen) - 6} more on the screen." if len(chosen) > 6 else ""
    return f"You have {count}{'' if everything else ' for ' + name}: {'; '.join(said)}.{more}"
