"""Checks the day plan with a fixed clock and a temporary file. Your own tasks are not touched.

Run: .venv\\Scripts\\python.exe 08_enhancements\\test_plan.py
"""
import tempfile
from datetime import datetime
from pathlib import Path

import plan

NOW = datetime(2026, 12, 23, 14, 0)  # a Wednesday
plan.FILE = Path(tempfile.mkdtemp()) / "tasks.json"
TIMES = {
    "at 6 to call Sam": "2026-12-23 18:00", "at 1 to eat": "2026-12-24 01:00", "at 6:30 p.m. to run": "2026-12-23 18:30",
    "tomorrow at 9 to study": "2026-12-24 09:00", "tomorrow at 5 to train": "2026-12-24 17:00", "in 10 minutes": "2026-12-23 14:10",
    "in half an hour": "2026-12-23 14:30", "in an hour and 15 minutes": "2026-12-23 15:15", "on Friday": "2026-12-25 09:00",
    "on friday at 10am": "2026-12-25 10:00", "tonight": "2026-12-23 20:00", "tomorrow evening": "2026-12-24 19:00",
    "at 8 in the evening": "2026-12-23 20:00", "on the 5th of January at 14:00": "2027-01-05 14:00", "at noon": "2026-12-24 12:00",
    "to call Sam at six": "2026-12-23 18:00", "in 2 hours": "2026-12-23 16:00", "2026-12-24T08:15": "2026-12-24 08:15",
    "next monday at 8:30 am": "2026-12-28 08:30", "to buy 3 eggs": None,
}
TALK = [
    ("Remind me at 6 to call Sam.", "I will remind you today at 18:00: Call Sam."),
    ("Hey Ultron, please remind me to buy milk tomorrow at 10", "I will remind you tomorrow at 10:00: Buy milk."),
    ("Set a timer for 5 minutes", "I will remind you in 5 minutes: Timer."),
    ("Remind me at 7 pm to leave for the airport", "I will remind you today at 19:00: Leave for the airport."),
    ("Cancel the reminder for the airport", "Cancelled: Leave for the airport."),
    ("remind me to breathe", "Tell me when, too."),
    ("remind me every day at 8 to run", "I cannot repeat"),
    ("Remind me today at 9 am to run", "Today at 09:00 has already passed."),
    ("Add a task: finish the report by Friday", "Saved for Friday: Finish the report."),
    ("add a task to water the plants", "Saved to your tasks: Water the plants."),
    ("What's my plan today?", "You have 2 things for today: Timer at 14:05; Call Sam at 18:00."),
    ("what do I have tomorrow", "You have 1 thing for tomorrow: Buy milk at 10:00."),
    ("Show me my tasks", "You have 5 things"),
    ("I finished the report", "Done: Finish the report."),
    ("cancel the reminder to call Sam", "Cancelled: Call Sam."),
    ("cancel the reminder to fly", "I have no open task like that."),
    ("Call me at 7 pm to leave for the airport", None), ("What is a plan?", None), ("What's my name?", None), ("I finished my dinner", None), ("What day is it today?", None),
    ("Tell me about today's weather", None), ("Delete all my files", None), ("What is the plan of Rome?", None),
]
passed = total = 0


def check(name, good, got):
    global passed, total
    total += 1
    passed += bool(good)
    if not good:
        print(f"FAIL {name}: {got}")


for text, right in TIMES.items():
    got = plan.when(text, NOW)[0]
    check(text, (got and f"{got:%Y-%m-%d %H:%M}") == right, got)
for text, right in TALK:
    got = plan.quick(text, NOW)
    check(text, got is None if right is None else (got or "").startswith(right), got)
check("not due yet", plan.due(datetime(2026, 12, 23, 14, 4)) == [], "early")
late = plan.due(datetime(2026, 12, 23, 14, 6))
check("due once", [t["title"] for t in late] == ["Timer"], late)
plan.change(late[0]["id"], "told")
check("not twice", plan.due(datetime(2026, 12, 23, 14, 7)) == [], "again")
print(f"{passed}/{total} passed")
