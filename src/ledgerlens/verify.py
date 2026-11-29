"""Check an answer against its evidence before it reaches the user.

Two rules:
  1. Every number in the answer must be traceable: a table value, a computed result, or a number that
     appears in a retrieved passage. Anything else is treated as a hallucinated figure.
  2. Every cited page must be a page the evidence actually came from.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

_CITE = re.compile(r"\[p\.?\s*(\d+)(?:\s*[,;]\s*p?\.?\s*(\d+))*\]", re.IGNORECASE)
_CITE_PAGES = re.compile(r"\d+")
_NUM = re.compile(r"(?<![\w.])\(?-?\d[\d,]*(?:\.\d+)?\)?%?")
_YEARISH = re.compile(r"^(19|20)\d{2}$")


def parse_number(token: str) -> float | None:
    t = token.strip().rstrip("%")
    neg = t.startswith("(") and t.endswith(")")
    t = t.strip("()").replace(",", "")
    if t.startswith("-"):
        neg, t = True, t[1:]
    try:
        v = float(t)
    except ValueError:
        return None
    return -v if neg else v


def cited_pages(text: str) -> set[int]:
    pages: set[int] = set()
    for m in _CITE.finditer(text):
        pages.update(int(p) for p in _CITE_PAGES.findall(m.group(0)))
    return pages


def numbers_in(text: str) -> list[tuple[str, float]]:
    stripped = _CITE.sub(" ", text)
    stripped = re.sub(r"\bFY\s?\d{2,4}(?:-\d{2})?\b", " ", stripped)  # period labels are not figures
    out = []
    for m in _NUM.finditer(stripped):
        tok = m.group(0)
        v = parse_number(tok)
        if v is None or _YEARISH.match(tok.strip("()%")):
            continue
        out.append((tok, v))
    return out


def _close(a: float, b: float) -> bool:
    if abs(a - b) <= 0.051:
        return True
    return b != 0 and abs(a - b) / abs(b) <= 0.005


@dataclass
class Verdict:
    ok: bool
    unsupported_numbers: list[str] = field(default_factory=list)
    bad_citations: list[int] = field(default_factory=list)
    missing_citation: bool = False

    def feedback(self) -> str:
        parts = []
        if self.unsupported_numbers:
            parts.append("These figures are not in the evidence or computed results; remove or correct them: "
                         + ", ".join(self.unsupported_numbers))
        if self.bad_citations:
            parts.append("These cited pages are not in the evidence: " + ", ".join(map(str, self.bad_citations)))
        if self.missing_citation:
            parts.append("Cite the page for every claim using [p.N].")
        return " ".join(parts)

    def as_dict(self) -> dict:
        return {"ok": self.ok, "unsupported_numbers": self.unsupported_numbers,
                "bad_citations": self.bad_citations, "missing_citation": self.missing_citation}


def verify(answer: str, refused: bool, records: list[dict], chunks: list, computations: list[dict]) -> Verdict:
    if refused:
        return Verdict(ok=True)
    allowed: list[float] = []
    for r in records:
        if r.get("status") == "found" and r.get("value") is not None:
            allowed.append(float(r["value"]))
    for c in computations:
        if c.get("result") is not None:
            allowed.append(float(c["result"]))
            allowed.append(abs(float(c["result"])))
    evidence_pages = {int(r["page"]) for r in records if r.get("status") == "found" and r.get("page")}
    for chunk in chunks:
        evidence_pages.add(chunk.page)
        allowed.extend(v for _, v in numbers_in(chunk.text))

    unsupported = []
    for tok, v in numbers_in(answer):
        candidates = (v, abs(v))
        if not any(_close(x, a) for x in candidates for a in allowed):
            unsupported.append(tok)
    pages = cited_pages(answer)
    bad = sorted(p for p in pages if p not in evidence_pages)
    missing = not pages
    return Verdict(ok=not unsupported and not bad and not missing,
                   unsupported_numbers=unsupported, bad_citations=bad, missing_citation=missing)
