"""Finds "Hey Ultron" in written words. Apart from the listener, so that waker.py starts quickly."""
import re
from difflib import SequenceMatcher

# Whisper may write the name a little differently.
WAKE = re.compile(
    r"^.*?\b(?:hey|hay|hi|he|a|eh|ey|okay|ok)?[\s,.!]*(?:ultr[oaeiu]\w*|ul[ -]?tron\w*|altron\w*|oltron\w*|all ?tron\w*)\b[\s,.!?:;-]*",
    re.I | re.S)

# "Hey Ultron" said quickly, as Whisper writes it: Hailtron, Paletron, Kaeldron, A Yul Tong.
TOGETHER = re.compile(r"[hpkc](ai|ei|ae|a|e)l(e|s|es)?[td]r(o|a|aw)ne?|[ae]?yultr?ong?|ul(s|c|th|st|sh)e?r[ao]n")


def split_wake(text: str) -> tuple[bool, str]:
    """("Hey Ultron, what time is it?") gives (True, "What time is it?")."""
    found = WAKE.match(text)
    if not found or len(found[0].split()) > 12:
        return False, text
    rest = text[found.end():].strip()
    return True, rest[:1].upper() + rest[1:]


def is_called(text: str, hinted: bool = False) -> bool:
    """For opening Ultron. Without the hint, Whisper writes the name as Ulfran, Yutron or Altron."""
    # "ultra low" and "ultrasound" are normal words. Only "hey ultra" can be the name.
    text = re.sub(r"(?<!hey )(?<!hey, )\bultra(?!n\b)\w*", "-", text.lower())
    if hinted and split_wake(text)[0]:
        return True
    words = re.findall(r"[a-z]+|-", text)
    words += [a + b for a, b in zip(words, words[1:])]           # "ul tron"
    return any(TOGETHER.fullmatch(w) or re.search("tr[aoeu]", w) and w not in ("neutron", "electron", "patron")
               and SequenceMatcher(None, w, "ultron").ratio() >= 0.72 for w in words)
