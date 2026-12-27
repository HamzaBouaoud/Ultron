"""Turns the bytes of a file the user allowed into plain text for the model."""
import io
import re
import zipfile
from pathlib import PurePath
from xml.etree import ElementTree

MAX_CHARS = 20_000  # about ten pages; the rest is left out and the user is told
MAX_XML = 20 * 1024 * 1024
TEXT_TYPES = {
    ".txt", ".md", ".csv", ".tsv", ".json", ".log", ".xml", ".html", ".css", ".js", ".ts",
    ".py", ".rs", ".java", ".c", ".cpp", ".h", ".cs", ".sql", ".yaml", ".yml", ".toml", ".ini",
}
WORD = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


class FileProblem(ValueError):
    """A problem with a message that can be shown to the user."""


def from_docx(data: bytes) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            entry = archive.getinfo("word/document.xml")
            if entry.file_size > MAX_XML:
                raise FileProblem("This Word file is too large.")
            xml = archive.read(entry)
        if b"<!DOCTYPE" in xml or b"<!ENTITY" in xml:  # never needed in a Word file
            raise FileProblem("This Word file is not safe to open.")
        root = ElementTree.fromstring(xml)
    except (zipfile.BadZipFile, KeyError, ElementTree.ParseError) as problem:
        raise FileProblem("This Word file is damaged or has a password.") from problem
    lines = []
    for paragraph in root.iter(f"{WORD}p"):
        lines.append("".join(
            node.text or "" if node.tag == f"{WORD}t" else "\t" if node.tag == f"{WORD}tab" else ""
            for node in paragraph.iter()))
    return "\n".join(lines)


def decode(data: bytes) -> str:
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16", errors="replace")
    if b"\x00" in data[:4096]:
        raise FileProblem("This does not look like a text file.")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")


def read(name: str, data: bytes) -> dict:
    ending = PurePath(name).suffix.lower()
    if ending == ".docx":
        text = from_docx(data)
    elif ending in TEXT_TYPES:
        text = decode(data)
    elif ending == ".pdf":
        raise FileProblem("I cannot read PDF files yet. Save it as a Word or text file.")
    else:
        raise FileProblem(f"I cannot read {ending or 'this kind of'} files. Choose a text or Word file.")
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if not text:
        raise FileProblem("This file has no text in it.")
    return {"text": text[:MAX_CHARS], "shortened": len(text) > MAX_CHARS}
