"""Check an answer against its evidence before it reaches the user.

Three rules:
  0. (claim level) Every figure that comes from a table or a calculation must sit in a sentence that names
     that row, sit next to the right period, point in the right direction, and carry a unit the report states.
     Without this, a real number attached to the wrong metric or the wrong year would pass rule 1.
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
    misattributed: list[str] = field(default_factory=list)

    def feedback(self) -> str:
        parts = []
        if self.unsupported_numbers:
            parts.append("These figures are not in the evidence or computed results; remove or correct them: "
                         + ", ".join(self.unsupported_numbers))
        if self.bad_citations:
            parts.append("These cited pages are not in the evidence: " + ", ".join(map(str, self.bad_citations)))
        if self.misattributed:
            parts.append("These figures are attached to the wrong metric, period, direction or unit; "
                         "use each value only with the row, column and unit it is listed under: "
                         + "; ".join(self.misattributed))
        if self.missing_citation:
            parts.append("Cite the page for every claim using [p.N].")
        return " ".join(parts)

    def as_dict(self) -> dict:
        return {"ok": self.ok, "unsupported_numbers": self.unsupported_numbers,
                "bad_citations": self.bad_citations, "missing_citation": self.missing_citation,
                "misattributed": self.misattributed}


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
    misattributed = check_claims(answer, records, chunks, computations) if not unsupported else []
    return Verdict(ok=not unsupported and not bad and not missing and not misattributed,
                   unsupported_numbers=unsupported, bad_citations=bad, missing_citation=missing,
                   misattributed=misattributed)


# ----------------------------------------------------------------------------- claim-level binding
_STOP = {"the", "of", "from", "and", "in", "on", "to", "for", "a", "an", "by", "per", "total"}
_PERIOD = re.compile(r"\bFY\s?(\d{2,4})(?:-(\d{2}))?\b", re.IGNORECASE)
_SENTENCE = re.compile(r"(?<=[.!?;])\s+(?=[A-Z(])")
_UP = re.compile(r"\b(rose|rise|grew|grow|growth|increase[ds]?|up|higher|gain(?:ed)?|improv\w*|expanded|jumped)\b", re.I)
_DOWN = re.compile(r"\b(fell|fall|declin\w*|decreas\w*|down|lower|drop(?:ped)?|reduc\w*|shrank|contract\w*)\b", re.I)
_SCALE = re.compile(r"^\s*(thousand|million|billion|trillion|lakh|crore|k|m|bn|mn)\b", re.I)
_SCALE_CANON = {"k": "thousand", "m": "million", "mn": "million", "bn": "billion"}
_WINDOW = 32  # characters searched on each side of a number for its period label


def _stem(w: str) -> str:
    return w[:-1] if len(w) > 3 and w.endswith("s") else w


def _tokens(text: str) -> set[str]:
    return {_stem(t) for t in re.findall(r"[a-z]+", text.lower()) if t not in _STOP}


def _mentions(sentence_tokens: set[str], label: str | None) -> bool:
    """True when the sentence names (at least half of the content words of) a row label."""
    want = _tokens(label or "")
    return bool(want) and len(want & sentence_tokens) / len(want) >= 0.5 and bool(want & sentence_tokens)


def _norm_period(text: str | None) -> str | None:
    m = _PERIOD.search(text or "")
    if m:
        y = m.group(1)
        return "FY" + (y if len(y) == 4 else "20" + y)
    m = re.search(r"(19|20)\d{2}", text or "")
    return "FY" + m.group(0) if m else None


_RIGHT = re.compile(r"^\W{0,3}(?:in|for|during|of|at|as of|by)?\s*(FY\s?\d{2,4}(?:-\d{2})?)\b", re.I)
_LEFT = re.compile(r"(FY\s?\d{2,4}(?:-\d{2})?)\W*((?:[A-Za-z]+\W+){0,3})$", re.I)
_LINKS = re.compile(r"\b(to|from|rose|grew|fell|and|versus|vs|up|down|than|compared)\b", re.I)


def _periods_near(sentence: str, start: int, end: int, others: list[tuple[int, int]]) -> set[str]:
    """The period label attached to the number at [start, end), if any.

    A label directly after the number ("18,375 in FY2025") wins; otherwise a label just before it with at
    most three plain words between ("In FY2025 net profit was 18,375"). Words that link two values (from,
    to, rose, versus...) break the attachment, so "from FY2024 to FY2025, profit rose from 15,675 to 18,375"
    is left unchecked rather than guessed. The search stops at neighbouring numbers.
    """
    left_bound = max([e for s, e in others if e <= start] + [0])
    right_bound = min([s for s, e in others if s >= end] + [len(sentence)])
    m = _RIGHT.match(sentence[end:right_bound])
    if m:
        p = _norm_period(m.group(1))
        return {p} if p else set()
    m = _LEFT.search(sentence[left_bound:start])
    if m and not _LINKS.search(m.group(2)):
        p = _norm_period(m.group(1))
        return {p} if p else set()
    return set()


def _facts(records: list[dict], computations: list[dict]) -> list[dict]:
    facts = []
    for r in records:
        if r.get("status") == "found" and r.get("value") is not None:
            facts.append({"kind": "table", "value": float(r["value"]), "labels": [r.get("attribute"), r.get("matched_label")],
                          "period": _norm_period(r.get("column")), "unit": r.get("unit")})
    for c in computations:
        if c.get("result") is None:
            continue
        labels = [i.get("metric") for i in c.get("inputs", [])] or [c.get("a", {}).get("metric")]
        periods = {_norm_period(i.get("column")) for i in c.get("inputs", [])}
        facts.append({"kind": "computed", "value": float(c["result"]), "labels": labels, "period": None,
                      "periods": {p for p in periods if p}, "op": c.get("op"), "unit": None})
    return facts


def _period_ok(fact: dict, near: set[str]) -> bool:
    if not near:
        return True  # no period attached to this figure: nothing to contradict
    if fact["kind"] == "table" and fact["period"]:
        return fact["period"] in near
    return not fact.get("periods") or bool(near & fact["periods"])


def check_claims(answer: str, records: list[dict], chunks: list, computations: list[dict]) -> list[str]:
    """Return one message per figure that is real but attached to the wrong metric, period, direction or unit.

    Deliberately conservative: a figure is only flagged when the sentence gives positive evidence of a
    mismatch (it names other rows but not this one, sits beside a different period, points the wrong way,
    or states a scale the report does not). Sentences that never name a row inherit the previous
    sentence's rows, and figures that also appear in a retrieved passage are left to the passage.
    """
    facts = _facts(records, computations)
    passage_numbers = [v for ch in chunks for _, v in numbers_in(ch.text)]
    problems: list[str] = []
    prev_tokens: set[str] = set()
    text = _CITE.sub(lambda m: " " * len(m.group(0)), answer)
    for sentence in _SENTENCE.split(text):
        stoks = _tokens(sentence)
        named = {i for i, f in enumerate(facts) if any(_mentions(stoks, lab) for lab in f["labels"])}
        if not named:  # pronoun sentence ("It rose to ..."): reuse what the previous sentence named
            named = {i for i, f in enumerate(facts) if any(_mentions(prev_tokens, lab) for lab in f["labels"])}
        else:
            prev_tokens = stoks
        spans = []
        for m in _NUM.finditer(re.sub(r"\bFY\s?\d{2,4}(?:-\d{2})?\b", lambda x: " " * len(x.group(0)), sentence)):
            v = parse_number(m.group(0))
            if v is not None and not _YEARISH.match(m.group(0).strip("()%")):
                spans.append((m, v))
        bounds = [(m.start(), m.end()) for m, _ in spans]
        for m, v in spans:
            matching = [i for i, f in enumerate(facts) if _close(v, f["value"]) or _close(abs(v), abs(f["value"]))]
            if not matching or any(_close(v, p) or _close(abs(v), abs(p)) for p in passage_numbers):
                continue  # not a table/computed figure, or also stated in a passage
            tok = m.group(0)
            ok_names = [i for i in matching if i in named]
            if not ok_names:
                problems.append(f"{tok} is not a value of the row(s) this sentence names")
                continue
            near = _periods_near(sentence, m.start(), m.end(), bounds)
            ok_period = [i for i in ok_names if _period_ok(facts[i], near)]
            if not ok_period:
                want = sorted({facts[i]["period"] or "/".join(sorted(facts[i].get("periods", []))) for i in ok_names})
                problems.append(f"{tok} is listed under {', '.join(want)} but is stated next to {', '.join(sorted(near))}")
                continue
            comp = [i for i in ok_period if facts[i]["kind"] == "computed"]
            if comp and not any(i for i in ok_period if facts[i]["kind"] == "table"):
                f = facts[comp[0]]
                if f.get("op") in ("growth_pct", "difference") and f["value"] != 0:
                    up, down = bool(_UP.search(sentence)), bool(_DOWN.search(sentence))
                    if (f["value"] > 0 and down and not up) or (f["value"] < 0 and up and not down):
                        problems.append(f"{tok} is a {'rise' if f['value'] > 0 else 'fall'} but the sentence says the opposite")
                        continue
            sc = _SCALE.match(sentence[m.end():])
            if sc:
                said = _SCALE_CANON.get(sc.group(1).lower(), sc.group(1).lower())
                units = {str(facts[i]["unit"] or "").lower() for i in ok_period if facts[i]["kind"] == "table"}
                if units and all(said not in u for u in units):
                    problems.append(f"{tok} {sc.group(1)}: the report states {', '.join(sorted(u or 'no unit' for u in units))}")
    return problems
