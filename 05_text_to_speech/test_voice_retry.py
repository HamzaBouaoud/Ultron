"""Checks what happens when Fish Audio hangs or refuses. Uses a stand-in, so nothing is sent.

Run: .venv\\Scripts\\python.exe 05_text_to_speech\\test_voice_retry.py
"""
import sys
import time
from pathlib import Path
from threading import Lock

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import fish  # noqa: E402
from service import web  # noqa: E402

SOUND = b"\x10\x00" * 4000
fish.NEXT_TRY, fish.LONGEST = 0.3, 1.5      # shorter waits, so that the test is quick
fish.key = lambda name: "test"
passed = total = 0
engines = []                                # the engine of every request


def check(name, good, got=""):
    global passed, total
    total += 1
    passed += bool(good)
    print("PASS" if good else "FAIL", name, "" if good else got)


def ask(*answers):
    """Each request gets the next answer: (seconds to wait, status). Returns samples, requests, seconds."""
    left, lock = list(answers), Lock()

    def reply(request):
        engines.append(request.headers["model"])
        with lock:
            wait, status = left.pop(0) if left else (9, 200)
        if wait >= fish.LONGEST:
            time.sleep(fish.LONGEST)
            raise httpx.ReadTimeout("hang")
        time.sleep(wait)
        return httpx.Response(status, content=SOUND if status == 200 else b"no")

    web.fresh = lambda: httpx.Client(transport=httpx.MockTransport(reply))
    web.client, fish.problem, start = web.fresh(), "", time.monotonic()
    try:
        size = sum(len(x) for x in fish.stream("Systems ready."))
    except fish.Failed:
        size = 0
    return size, len(answers) - len(left), time.monotonic() - start


got = ask((0, 200), (0, 200))
check("works at once with one request", got[:2] == (4000, 1), got)
got = ask((9, 200), (0, 200))
check("the first hangs, the second speaks", got[0] == 4000 and got[2] < 0.8, got)
got = ask((9, 200), (9, 200), (0, 200))
check("two hang, the third speaks", got[0] == 4000 and got[2] < 1.1, got)
got = ask((1.0, 200), (9, 200), (9, 200))
check("a slow first request is still used, and heard once", got[0] == 4000 and got[2] < 1.4, got)
got = ask((0, 503), (0, 200))
check("server error: asks again at once", got[:2] == (4000, 2) and got[2] < 0.3, got)
got = ask((9, 200), (9, 200), (9, 200))
check("all hang: gives up in time and says so", got[0] == 0 and got[2] < 2.2 and fish.problem == "Fish Audio is not answering", got)
check("the warning shows now", web.still_true(fish.problem, fish.failed_at))
check("the warning goes away by itself", not web.still_true(fish.problem, time.monotonic() - web.PASSING - 1))
got = ask((0, 402), (0, 200))
check("no second request without credit", got[:2] == (0, 1) and web.still_true(fish.problem, 0), got)
fish.working = 0
engines.clear()
ask((9, 200), (0, 200))
ask((0, 200))
check("the other engine helps, and is asked first next time", engines == [*fish.ENGINES, fish.ENGINES[1]], engines)
check("only free engines", all(name.endswith("-free") for name in fish.ENGINES))
print(f"{passed}/{total} passed")
