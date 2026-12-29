"""Finds "Hey Ultron" in written words. Apart from the listener, so that waker.py starts quickly."""
import re

# Whisper may write the name a little differently.
WAKE = re.compile(
    r"^.*?\b(?:hey|hay|hi|he|a|eh|ey|okay|ok)?[\s,.!]*(?:ultr[oaeiu]\w*|ul[ -]?tron\w*|altron\w*|oltron\w*|all ?tron\w*)\b[\s,.!?:;-]*",
    re.I | re.S)


def split_wake(text: str) -> tuple[bool, str]:
    """("Hey Ultron, what time is it?") gives (True, "What time is it?")."""
    found = WAKE.match(text)
    if not found or len(found[0].split()) > 12:
        return False, text
    rest = text[found.end():].strip()
    return True, rest[:1].upper() + rest[1:]
