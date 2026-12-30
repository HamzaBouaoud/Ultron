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


def length_of(found: re.Match) -> timedelta:
    """The time in "in two hours and 5 minutes" or "10 minute timer"."""
    groups = found.groups()
    if groups[0] and "half" in groups[0].lower():
        return timedelta(minutes=30)
    long = len(groups) == 5                      # SPAN, not SHORT_SPAN
    amount, half, unit = groups[1:4] if long else groups
    seconds = {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}[unit[0].lower()]
    length = timedelta(seconds=number(amount) * seconds + (seconds / 2 if half else 0))
    if long and groups[4]:
        length += timedelta(minutes=number(groups[4]))
    return length


def date_of(found: re.Match, today: datetime) -> datetime:
    """The next "3 March" or "March 3rd"."""
    day, month = (found[1], found[2]) if found[1] else (found[4], found[3])
    try:
        date = datetime(today.year, MONTHS.index(month[:3].lower()) + 1, int(day))
        return date if date >= today else date.replace(year=today.year + 1)
    except ValueError:
        raise Past("That date does not exist.")


def day_of(name: str, today: datetime) -> datetime:
    """The next "tomorrow" or "friday"."""
    if name in DAYS:
        return today + timedelta(days=(DAYS.index(name) - today.weekday()) % 7 or 7)
    return today + timedelta(days={"today": 0, "tonight": 0, "tomorrow": 1, "day after tomorrow": 2}[name])


def read_clock(found: re.Match) -> tuple[int, int, str]:
    """Hour, minute, and "am", "pm" or nothing."""
    g = found.groups()
    half = (g[2] or "").lower().replace(".", "")
    hour, minute = (g[0], g[1]) if g[0] else (g[3], g[4]) if g[3] else (g[6], g[7])
    hour, minute = number(hour), int(minute or 0)
    if hour > 23 or minute > 59 or (half and not 1 <= hour <= 12):
        raise Past("That time does not exist.")
    return hour, minute, half


def at_clock(clock: re.Match, day: datetime | None, part: str | None, now: datetime) -> datetime:
    hour, minute, half = read_clock(clock)
    base = day or midnight(now)
    if half:
        hour = hour % 12 + (12 if half == "pm" else 0)
    elif part in ("afternoon", "evening", "night", "tonight") and hour < 12:
        hour += 12
    elif 1 <= hour <= 12 and part != "morning":
        # "at 6" can mean two times. Take the next one that is still to come.
        if base == midnight(now):
            early = base + timedelta(hours=hour % 12, minutes=minute)
            for moment in (early, early + timedelta(hours=12)):
                if moment > now:
                    return moment
            if day is None:
                return early + timedelta(days=1)
        elif hour < 7:
            hour += 12
    return coming(base + timedelta(hours=hour, minutes=minute), day, now)


def midnight(now: datetime) -> datetime:
    return datetime(now.year, now.month, now.day)


def coming(moment: datetime, day: datetime | None, now: datetime) -> datetime:
    """Without a named day, a time that has passed means tomorrow."""
    return moment + timedelta(days=1) if moment <= now and day is None else moment


def when(text: str, now: datetime) -> tuple[datetime | None, bool, str]:
    """The moment named in the text, whether it had a clock time, and the text without it."""
    try:
        exact = datetime.fromisoformat(text.strip())
        return exact.replace(tzinfo=None), len(text.strip()) > 10, ""
    except ValueError:
        pass
    if found := SPAN.search(text) or SHORT_SPAN.search(text):
        return now + length_of(found), True, cut(text, found)

    today, day, part = midnight(now), None, None
    if found := DATE.search(text):
        day = date_of(found, today)
        text = cut(text, found)
    elif found := NAMED_DAY.search(text):
        name = found[1].lower()
        day, part = day_of(name, today), "tonight" if name == "tonight" else (found[2] or "").lower() or None
        text = cut(text, found)
    if clock := CLOCK.search(text):
        text = cut(text, clock)
    if found := PART.search(text):
        part = found[1].lower()
        text = cut(text, found)

    if clock:
        return at_clock(clock, day, part, now), True, text
    if part == "midnight":
        return (day or today) + timedelta(days=1), True, text
    if part:
        return coming((day or today) + timedelta(hours=PARTS[part]), day, now), True, text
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


def add(title: str, due: str = "", at: datetime | None = None, timed: bool = True, remind: bool = True) -> dict:
    with lock:
        tasks = load()
        item = {
            "id": max((t["id"] for t in tasks), default=0) + 1, "title": title, "due": due,
            "at": at.isoformat(timespec="seconds") if at else None, "timed": bool(at and timed),
            "remind": bool(at and remind), "told": False, "state": "open",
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
    """what: done, open, told, later (remind again in 10 minutes) or cancelled."""
    with lock:
        tasks = load()
        item = next((t for t in tasks if t["id"] == number_), None)
        if not item:
            return None
        if what == "told":
            item["told"] = True
        elif what == "later":
            item.update(at=(datetime.now() + timedelta(minutes=10)).isoformat(timespec="seconds"), timed=True, remind=True, told=False, state="open")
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


REMIND = re.compile(r"^(?:remind me|set (?:me )?(?:a |an )?(?:new )?(?:reminder|alarm|timer)|wake me(?: up)?)\b\s*(.*)$", re.I)
ADD = re.compile(r"^(?:add|create|save|make|note)(?: down)?(?: me)?(?: a| an)?(?: new)? (?:task|to-?do)s?\b\s*:?\s*(.+)$", re.I)
PLAN = re.compile(r"^(?:what(?:'s| is| are)|show(?: me)?|tell me|read(?: me)?|list|do i have|what do i have)\s+(?:anything |any )?"
                  r"(?:(?:my|the|planned|on my) )?(?:(plan|agenda|schedule|day|tasks?|reminders?|to-?do(?: list)?|task list|day plan)\s*)?"
                  r"(?:(?:for|on|planned|due|left)\s*)*(today|tomorrow|this week)?$", re.I)
DONE = re.compile(r"^(?:i(?:'ve| have)? (?:finished|completed|done|did)|mark|check off|tick off|complete)\s+(.+?)(?:\s+as)?(?:\s+(?:done|finished|complete|completed))?$", re.I)
CANCEL = re.compile(r"^(?:cancel|delete|remove|forget)\s+(?:the |my )?(?:(?:reminder|task|alarm|timer|to-?do)\b\s*(?:to|for|about|called)?\s*(.*)|(.+?)\s+(?:reminder|task))$", re.I)
REPEAT = re.compile(r"\b(every|each)\s+(day|week|month|morning|evening|night|hour|" + "|".join(DAYS) + r")|\b(daily|weekly)\b", re.I)
POLITE = re.compile(r"^(?:(?:hey|ok|okay|ultron|please|can you|could you|would you)[\s,]+)+|[\s,]+(?:please|ultron|thanks)$", re.I)
# Small words left around the title, once the time is taken out.
EXTRA = re.compile(r"^(?:(?:to|that|about|for|called|me|i (?:have|need) to)\b[\s:,]*)+|[\s,:]+$|\s+(?:to|at|on|by|for)$", re.I)
SMALL = {"the", "a", "an", "to", "my", "for", "of", "at", "task", "reminder"}


def match(words: str, tasks: list[dict]) -> list[dict]:
    """The open tasks that contain all the important words."""
    wanted = set(re.findall(r"\w+", words.lower())) - SMALL
    return [t for t in tasks if wanted and wanted <= set(re.findall(r"\w+", t["title"].lower()))]


def save(text: str, words: str, remind: bool, now: datetime) -> str | None:
    """Add a reminder or a task from its words, and say so."""
    if REPEAT.search(text):
        return "I cannot repeat a reminder yet. Give me one time, and I will remind you once."
    try:
        at, timed, title = when(words, now)
    except Past as why:
        return str(why)
    title = EXTRA.sub("", title.strip(" ,:")).strip()
    if remind and not at:
        return "Tell me when, too. For example: remind me at 6 to call Sam."
    if not remind and not title:
        return None
    if at and at <= now:
        return f"{spoken(at, timed, now).capitalize()} has already passed. Give me a later time."
    title = title or ("Timer" if "timer" in text.lower() else "Wake up" if re.search("alarm|wake", text, re.I) else "Reminder")
    title = title[0].upper() + title[1:200]
    add(title, "", at, timed)
    if not at:
        return f"Saved to your tasks: {title}."
    if not remind:
        return f"Saved for {spoken(at, timed, now).removeprefix('on ')}: {title}."
    left = (at - now).total_seconds()
    lead = spoken(at, True, now)
    if left < 3600 and SPAN.search(text) or SHORT_SPAN.search(words):
        count, unit = (round(left / 60), "minute") if left >= 60 else (round(left), "second")
        lead = f"in {count} {unit}{'' if count == 1 else 's'}"
    return f"I will remind you {lead}: {title}."


def close(hits: list[dict], status: str, none: str | None) -> str | None:
    """Mark the one task that was meant, or ask which one."""
    if len(hits) == 1:
        change(hits[0]["id"], status)
        return f"{status.capitalize()}: {hits[0]['title']}."
    return f"Which one do you mean: {listed([t['title'] for t in hits[:4]])}?" if hits else none


def quick(message: str, now: datetime | None = None) -> str | None:
    """Answer a plain sentence about tasks, or return None if it is about something else."""
    now = now or datetime.now()
    text = message.strip().replace("’", "'")
    while (shorter := POLITE.sub("", text.strip(" .!?"))) != text:
        text = shorter
    if len(text) > 250:
        return None
    if found := REMIND.match(text):
        return save(text, found[1], True, now)
    if found := ADD.match(text):
        return save(text, found[1], False, now)
    if (asked := PLAN.match(text)) and (asked[1] or asked[2]):
        return tell(asked[2], asked[1], now)
    tasks = [t for t in load() if is_open(t)]
    if found := DONE.match(text):
        return close(match(found[1], tasks), "done", None)
    if found := CANCEL.match(text):
        words = found[1] or found[2]
        return close(match(words, tasks) if words else tasks[-1:], "cancelled", "I have no open task like that.")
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
