"""Checks the research code without using the internet or the Groq limit.

Run: .venv\\Scripts\\python.exe 08_enhancements\\test_research.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import research

passed = total = 0


def check(name, good, got=""):
    global passed, total
    total += 1
    passed += bool(good)
    if not good:
        print(f"FAIL {name}: {got}")


def refused(work):
    try:
        work()
    except research.Failed:
        return True
    return False


tools = [{"search_results": {"results": [{"title": "Exa", "url": "https://exa.ai/search?q=a"}, {"title": "Moon &amp; Mars", "url": "https://www.b.org/x"},
                                         {"title": "Bad", "url": "javascript:alert(1)"}, {"title": "News", "url": "https://c.com/y"}]}},
         {"search_results": {"results": [{"title": "c.com - viewing lines [0 - 9] of 9", "url": "https://c.com/y"}]}}, {"search_results": None}]
rows = research.sources(tools)
check("read pages first", [r["url"] for r in rows] == ["https://c.com/y", "https://www.b.org/x"], rows)
check("titles", rows[0]["title"] == "News" and rows[1]["title"] == "Moon & Mars" and rows[0]["read"], rows)
check("source marks", research.without_marks("It is **far** 【1†L1-L2】【2†L3】 .") == "It is far.", research.without_marks("It is **far** 【1†L1-L2】 ."))
for bad in ("https://127.0.0.1/", "https://localhost/", "https://192.168.1.1/", "https://10.0.0.5/", "https://[::1]/", "http://example.com/",
            "https://example.com:8765/", "file:///C:/Windows/win.ini"):
    check(f"refuse {bad}", refused(lambda: research.check_public(bad)))
check("only sources", refused(lambda: research.picture("https://example.com/")))
page = '<meta content="/a.jpg?x=1&amp;y=2" property="og:image"><meta name="description" content="b">'
check("picture address", research.picture_address(page, "https://c.com/y/z") == "https://c.com/a.jpg?x=1&y=2")
print(f"{passed}/{total} passed")
