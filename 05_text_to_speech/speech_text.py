"""Turns an LLM answer into text that sounds right when spoken."""
import html
import re

ABBREVIATIONS = {
    "e.g.": "for example", "i.e.": "that is", "etc.": "and so on", "vs.": "versus",
    "Dr.": "Doctor", "Mr.": "Mister", "Mrs.": "Missus", "approx.": "approximately",
}
UNITS = [
    (r"(?<=\d)\s*°\s*C\b", " degrees Celsius"), (r"(?<=\d)\s*°\s*F\b", " degrees Fahrenheit"),
    (r"(?<=\d)\s*°", " degrees"), (r"(?<=\d)\s*km/h\b", " kilometers per hour"),
    (r"(?<=\d)\s*%", " percent"), (r"(?<=\d)\s*km\b", " kilometers"),
    (r"(?<=\d)\s*kg\b", " kilograms"), (r"(?<=\d)\s*GB\b", " gigabytes"),
    (r"(?<=\d)\s*[×*]\s*(?=\d)", " times "), (r"(?<=\d)\s+/\s+(?=\d)", " divided by "),
    (r"(?<=\d)\s*÷\s*(?=\d)", " divided by "), (r"(?<=\d)\s+\+\s+(?=\d)", " plus "),
    (r"(?<=\d)\s+[-−]\s+(?=\d)", " minus "), (r"(?<!\w)[-−](?=\d)", "minus "),
    (r"\s*=\s*", " equals "), (r"\s*≈\s*", " is about "), (r"\s&\s", " and "),
    (r"\bn8n\b", "n eight n"),
]
EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\u2190-\u21FF\uFE0F\u200D]")


def clean(text: str) -> str:
    """Remove Markdown and symbols, and end each line so the voice pauses there."""
    text = re.sub(r"```.*?(```|\Z)", "\nThe code is on the screen.\n", text, flags=re.S)
    code: list[str] = []  # keep `inline_code` safe from the emphasis rules below

    def hide(match: re.Match) -> str:
        code.append(match[1])
        return f"\x00{len(code) - 1}\x00"

    text = re.sub(r"`([^`\n]+)`", hide, text)
    text = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", text)      # images: keep the description
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)       # links: keep the words
    text = re.sub(r"<?https?://[^\s>)]*[^\s>).,!?;:]>?", "a link", text)
    text = re.sub(r"</?[A-Za-z][^<>]*>", " ", text)            # HTML tags
    lines = []
    for line in text.splitlines():
        line = line.strip()
        if not line or re.fullmatch(r"[-*_=\s]{3,}|\|?[\s:|-]+\|?", line):
            continue  # blank lines, rulers and table separators
        line = re.sub(r"^(#{1,6}\s+|>\s*|[-*+•]\s+(\[[ xX]\]\s+)?)+", "", line)
        line = re.sub(r"^(\d+)[.)]\s+", r"\1: ", line)
        if line.startswith("|"):
            line = ", ".join(c.strip() for c in line.strip("|").split("|") if c.strip())
        line = re.sub(r"(\*\*|__|~~)(.+?)\1", r"\2", line)
        line = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"\1", line)
        line = re.sub(r"(?<!\w)_(.+?)_(?!\w)", r"\1", line)
        line = EMOJI.sub("", line).strip()
        if re.search(r"\w", line):
            lines.append(line if re.search(r"[.!?:;,…][\"')\]]*$", line) else line + ".")
    text = " ".join(lines)
    text = re.sub(r"\x00(\d+)\x00", lambda m: code[int(m[1])].replace("_", " "), text)
    text = html.unescape(text)
    for short, spoken in ABBREVIATIONS.items():
        text = re.sub(rf"(?<!\w){re.escape(short)}", spoken, text)
    for pattern, spoken in UNITS:
        text = re.sub(pattern, spoken, text)
    text = re.sub(r"\s*—\s*|\s+–\s+", ", ", text)
    text = re.sub(r"(?<=\w)_+(?=\w)", " ", text)               # snake_case
    text = re.sub(r"[*#`|~<>\\^{}\[\]]", " ", text)
    text = re.sub(r"\s+([.,!?;:])", r"\1", text)
    return re.sub(r"\s+", " ", text).strip()


def sentences(text: str, short: int = 25, long: int = 280) -> list[str]:
    """Split an answer into parts, so the first one can play while the rest is made."""
    parts: list[str] = []
    for piece in re.split(r"(?<=[.!?…])[\"')]*\s+(?=[\"'(]?[A-Z0-9])", clean(text)):
        while len(piece) > long:  # one huge sentence: break at a comma or a space
            cut = max(piece.rfind(", ", 0, long) + 1, 0) or piece.rfind(" ", 0, long)
            cut = cut if cut > 0 else long
            parts.append(piece[:cut].strip())
            piece = piece[cut:].strip()
        if parts and len(parts[-1]) < short:  # "Yes." sounds better with what follows
            parts[-1] += " " + piece
        elif piece:
            parts.append(piece)
    return parts
