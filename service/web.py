"""One shared web client for Groq, Fish Audio and the weather.

On a weak Wi-Fi, opening a connection sometimes hangs for seconds. Open connections are
reused, and one that does not open within 2 seconds is tried again.
"""
import time

import httpx

PASSING = 120       # a hiccup is shown in the app for this many seconds


def fresh() -> httpx.Client:
    """A client without old connections. One of those can hang without an error."""
    return httpx.Client(transport=httpx.HTTPTransport(retries=2, limits=httpx.Limits(keepalive_expiry=120)))


client = fresh()


def still_true(problem: str, since: float) -> bool:
    """A wrong key stays wrong, but a service that did not answer once may be fine by now."""
    passing = problem.endswith(("is not answering", "limit reached"))
    return bool(problem) and (not passing or time.monotonic() - since < PASSING)


def limit(seconds: float) -> httpx.Timeout:
    return httpx.Timeout(seconds, connect=2)
