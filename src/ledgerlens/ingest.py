"""Turn a PDF into page-numbered chunks of text for retrieval."""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path

import pdfplumber


@dataclass(frozen=True)
class Chunk:
    id: str
    page: int
    text: str


@dataclass
class Document:
    path: Path
    pages: list[str]
    chunks: list[Chunk] = field(default_factory=list)

    @property
    def fingerprint(self) -> str:
        return hashlib.sha1(self.path.read_bytes()).hexdigest()[:12]


_SENT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9(])")


def _chunk_page(text: str, page: int, size: int, overlap: int) -> list[tuple[int, str]]:
    """Split one page into windows of whole sentences, about ``size`` characters each."""
    text = re.sub(r"[ \t]+", " ", text)
    # A short line with no closing punctuation is a heading: end it so it never fuses with the next sentence.
    lines = text.split("\n")
    for i, line in enumerate(lines[:-1]):
        s = line.strip()
        if s and len(s) <= 60 and s[-1] not in ".:;,!?" and not re.search(r"\d[\d,.]*\)?$", s):
            lines[i] = s + "."
    text = "\n".join(lines)
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n|\n(?=[A-Z][^\n]{0,60}\n)", text) if p.strip()]
    sentences: list[str] = []
    for para in paragraphs:
        sentences.extend(s.strip() for s in _SENT.split(para.replace("\n", " ")) if s.strip())
    out, cur = [], ""
    for s in sentences:
        if cur and len(cur) + len(s) + 1 > size:
            out.append((page, cur))
            tail = cur[-overlap:]
            cur = tail[tail.find(" ") + 1:] + " " + s if overlap else s
        else:
            cur = f"{cur} {s}".strip()
    if cur:
        out.append((page, cur))
    return out


def load_pdf(path: str | Path, size: int = 600, overlap: int = 120) -> Document:
    path = Path(path)
    with pdfplumber.open(path) as pdf:
        pages = [(p.extract_text() or "") for p in pdf.pages]
    doc = Document(path=path, pages=pages)
    n = 0
    for i, text in enumerate(pages, start=1):
        for page, body in _chunk_page(text, i, size, overlap):
            n += 1
            doc.chunks.append(Chunk(id=f"C{n}", page=page, text=body))
    return doc
