"""Writes documents. The app saves them on the desktop, so this part never touches a file.

wanted()  understands "write a PDF about volcanoes" and "save that as a Word document"
write()   lets the language model write the text, with web sources if the user asks for them
docx()    packs the text as a Word file, which is a zip of small XML files
"""
import io
import re
import zipfile
from xml.sax.saxutils import escape

import httpx

import research
from service import groq, web

OLLAMA = "http://127.0.0.1:11434/api/chat"
KINDS = {"pdf": "pdf", "word": "docx", "docx": "docx", "document": "docx", "text": "txt", "txt": "txt"}
KIND = r"(pdf|word|docx|document|text|txt)(?: (?:file|document|doc))?s?"
POLITE = r"^(?:(?:hey|ok|okay|ultron|please|can you|could you|would you|i want you to)[\s,]+)*"
MAKE = re.compile(POLITE + r"(?:write|create|make|generate|prepare|draft|produce|put together|i (?:need|want)|give me)\b(?: me)?(.*?)\b" + KIND + r"\b(.*)$", re.I)
KEEP = re.compile(POLITE + r"(?:save|put|turn|export|write|convert|make)\s+(?:this|that|it|your (?:last )?answer|the (?:last )?answer|(?:our|this|the) (?:conversation|chat))\s+"
                  r"(?:down )?(?:as|in|into|to)\s+(?:a |an )?(?:new )?" + KIND + r"\b(.*)$", re.I)
MINE = re.compile(r"\b(my|your|the|this|that|which|these)\s*(?:\w+\s+)?$", re.I)
PLACE = re.compile(r"[\s,]*\b(?:and )?(?:save|put|store)?\s*(?:it |that |this )?(?:on|to|onto|in) (?:my |the )?desktop\b", re.I)
WEB = re.compile(r"\b(?:web|internet|online|latest|newest|recent|news|today|this week|research|sources?)\b", re.I)
ORDERS = (
    "You write documents that are saved as files. Write in Markdown: one # title, then ## sections with paragraphs, and - lists where they help. "
    "No tables, no code blocks, no links, no closing remarks to the user. Use the language that the user asks for, otherwise the language of the request. "
    "Write 300 to 700 words unless the request says otherwise. Never invent personal details, quotes, statistics or sources: "
    "leave a short blank in square brackets where only the user knows the detail."
)


class Failed(Exception):
    pass


def wanted(message: str) -> dict | None:
    text = re.sub(r"\s+", " ", message.strip()).rstrip(".!? ")
    if "?" in text or len(text) > 1500:
        return None
    if found := KEEP.match(text):
        return {"kind": KINDS[found[1].lower()], "request": text, "keep": True, "web": False}
    found = MAKE.match(text)
    if not found or MINE.search(found[1]):
        return None
    rest = PLACE.sub("", found[1] + " " + found[3]).strip(" ,")
    if len(rest.split()) < 2:  # "write a document", but about what?
        return None
    return {"kind": KINDS[found[2].lower()], "request": PLACE.sub("", text).strip(" ,"), "keep": False, "web": bool(WEB.search(text))}


def write(request: str, talk: str, use_web: bool, local: bool) -> dict:
    """The document as a title and simple blocks."""
    orders = ORDERS + (f"\nThe conversation so far, in case the request refers to it:\n{talk[-6000:]}" if talk else "")
    found: list[dict] = []
    if use_web:
        try:
            result = research.search(request, orders=orders + "\n" + research.ONLY_PAGES, longest=2600)
        except research.Failed as why:
            raise Failed(f"I could not search the web, so I wrote nothing. {why}")
        text, found = result["answer"], [s for s in result["sources"] if s["read"]]
    else:
        messages = [{"role": "system", "content": orders}, {"role": "user", "content": request}]
        text = from_local(messages) if local else from_groq(messages)
    title, blocks = parse(text)
    if not blocks:
        raise Failed("The model wrote nothing useful. Please ask again.")
    if found:
        blocks.append({"type": "h", "text": "Sources"})
        blocks += [{"type": "li", "text": f"{s['title']}: {s['url']}"} for s in found]
    return {"title": title, "blocks": blocks}


def from_groq(messages: list) -> str:
    try:
        return groq.chat({"messages": messages, "temperature": 0.5, "max_completion_tokens": 2600}, seconds=25)["choices"][0]["message"]["content"] or ""
    except groq.Failed:
        return from_local(messages)


def from_local(messages: list) -> str:
    try:
        reply = web.client.post(OLLAMA, timeout=web.limit(110), json={
            "model": "qwen3-vl:4b-instruct", "messages": messages, "stream": False, "keep_alive": "30m",
            "options": {"num_ctx": 6144, "num_predict": 1200, "temperature": 0.4}})
        reply.raise_for_status()
        return reply.json()["message"]["content"]
    except (httpx.HTTPError, KeyError, ValueError):
        raise Failed("No language model is answering, so I wrote nothing.")


def parse(text: str) -> tuple[str, list[dict]]:
    title, blocks, paragraph = "", [], []

    def end():
        if paragraph:
            blocks.append({"type": "p", "text": " ".join(paragraph)})
            paragraph.clear()

    for line in text.replace("\r", "").split("\n"):
        line = re.sub(r"\*\*|__|`", "", line).strip()
        if not line or re.fullmatch(r"[-*_]{3,}", line):
            end()
        elif found := re.match(r"(#+)\s+(.+)", line):
            end()
            if len(found[1]) == 1 and not title:
                title = found[2]
            else:
                blocks.append({"type": "h", "text": found[2]})
        elif found := re.match(r"(?:[-*•]|(\d+)[.)])\s+(.+)", line):
            end()
            blocks.append({"type": "li", "text": (f"{found[1]}. " if found[1] else "") + found[2]})
        else:
            paragraph.append(line)
    end()
    return title or (blocks[0]["text"][:60] if blocks else ""), blocks


# ---------- Word ----------

NAMESPACE = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
STYLES = f"""{HEAD}<w:styles {NAMESPACE}>
<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:cs="Calibri"/><w:sz w:val="22"/></w:rPr></w:rPrDefault>
<w:pPrDefault><w:pPr><w:spacing w:after="140" w:line="276" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults>
<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>
<w:style w:type="paragraph" w:styleId="Title"><w:name w:val="Title"/><w:rPr><w:b/><w:sz w:val="44"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/><w:pPr><w:keepNext/><w:spacing w:before="280" w:after="100"/><w:outlineLvl w:val="0"/></w:pPr><w:rPr><w:b/><w:color w:val="B3301A"/><w:sz w:val="28"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="ListParagraph"><w:name w:val="List Paragraph"/><w:pPr><w:spacing w:after="60"/><w:ind w:left="425" w:hanging="283"/></w:pPr></w:style>
</w:styles>"""


def docx(title: str, blocks: list[dict]) -> bytes:
    def paragraph(style: str, text: str) -> str:
        # Characters that XML does not allow would make Word refuse the file.
        text = escape(re.sub(r"[\x00-\x08\x0b-\x1f]", "", text))
        return f'<w:p><w:pPr><w:pStyle w:val="{style}"/></w:pPr><w:r><w:t xml:space="preserve">{text}</w:t></w:r></w:p>'

    names = {"h": "Heading1", "p": "Normal", "li": "ListParagraph"}
    inside = [paragraph("Title", title)]
    for b in blocks:
        mark = "• " if b["type"] == "li" and not re.match(r"\d+\. ", b["text"]) else ""
        inside.append(paragraph(names[b["type"]], mark + b["text"]))
    page = '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1300" w:right="1300" w:bottom="1300" w:left="1300" w:header="700" w:footer="700" w:gutter="0"/></w:sectPr>'
    kinds = "application/vnd.openxmlformats-officedocument.wordprocessingml"
    links = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    files = {
        "[Content_Types].xml": f'{HEAD}<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="{kinds}.document.main+xml"/><Override PartName="/word/styles.xml" ContentType="{kinds}.styles+xml"/></Types>',
        "_rels/.rels": f'{HEAD}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="{links}/officeDocument" Target="word/document.xml"/></Relationships>',
        "word/_rels/document.xml.rels": f'{HEAD}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="{links}/styles" Target="styles.xml"/></Relationships>',
        "word/document.xml": f"{HEAD}<w:document {NAMESPACE}><w:body>{''.join(inside)}{page}</w:body></w:document>",
        "word/styles.xml": STYLES,
    }
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w", zipfile.ZIP_DEFLATED) as pack:
        for name, text in files.items():
            pack.writestr(name, text)
    return data.getvalue()


def plain(title: str, blocks: list[dict]) -> str:
    lines = [title, "=" * len(title), ""]
    for b in blocks:
        lines += ["", b["text"], "-" * len(b["text"])] if b["type"] == "h" else ["- " + b["text"]] if b["type"] == "li" else [b["text"], ""]
    return "\r\n".join(lines) + "\r\n"
