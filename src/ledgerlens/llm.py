"""LLM backends.

GeminiLLM is the real model. OfflineLLM is a deterministic, rule-based stand-in with the same
interface: it lets the whole pipeline run in tests and CI without a key or network. Offline results
measure the plumbing (retrieval, tools, verification), not language-model quality.
"""
from __future__ import annotations

import json
import re
import time
from typing import Protocol

from .prompts import ANSWER_SYSTEM, PLAN_SYSTEM, answer_prompt
from .retrieve import tokenize
from .tools import _period_rank


class LLM(Protocol):
    name: str
    usage: dict

    def plan(self, question: str) -> dict: ...
    def answer(self, question: str, records: list[dict], computations: list[dict], chunks: list, feedback: str = "") -> dict: ...
    def embed(self, texts: list[str]) -> list[list[float]] | None: ...


def _loads(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.MULTILINE).strip()
    return json.loads(text)


class GeminiLLM:
    def __init__(self, api_key: str, model: str, embed_model: str, min_interval: float = 0.0, timeout: float = 60.0,
                 plan_model: str = ""):
        from google import genai
        from google.genai import types

        self.name = f"gemini:{model}" + (f"+{plan_model}" if plan_model and plan_model != model else "")
        self.model = model
        self.plan_model = plan_model or model
        self.embed_model = embed_model
        self.min_interval = min_interval
        self._last = 0.0
        # One attempt per request inside the SDK; ledgerlens does its own short, visible retries.
        self.client = genai.Client(api_key=api_key, http_options=types.HttpOptions(
            timeout=int(timeout * 1000), retry_options=types.HttpRetryOptions(attempts=1)))
        self.usage = {"calls": 0, "input_tokens": 0, "output_tokens": 0}

    def _pace(self) -> None:
        wait = self.min_interval - (time.monotonic() - self._last)
        if wait > 0:
            time.sleep(wait)
        self._last = time.monotonic()

    def _generate(self, system: str, prompt: str, model: str | None = None) -> dict:
        from google.genai import types

        cfg = types.GenerateContentConfig(system_instruction=system, temperature=0.0,
                                          response_mime_type="application/json")
        for attempt in range(4):
            try:
                self._pace()
                resp = self.client.models.generate_content(model=model or self.model, contents=prompt, config=cfg)
                break
            except Exception as exc:  # free tier returns 429 / 503 under load
                if attempt == 3 or not re.search(r"429|503|RESOURCE_EXHAUSTED|UNAVAILABLE", str(exc)):
                    raise
                time.sleep(2 ** attempt * 4)
        self.usage["calls"] += 1
        meta = getattr(resp, "usage_metadata", None)
        if meta:
            self.usage["input_tokens"] += meta.prompt_token_count or 0
            self.usage["output_tokens"] += meta.candidates_token_count or 0
        return _loads(resp.text)

    def plan(self, question: str) -> dict:
        return self._generate(PLAN_SYSTEM, f"QUESTION: {question}", model=self.plan_model)

    def answer(self, question, records, computations, chunks, feedback=""):
        return self._generate(ANSWER_SYSTEM, answer_prompt(question, records, computations, chunks, feedback))

    def embed(self, texts: list[str]) -> list[list[float]] | None:
        out: list[list[float]] = []
        for i in range(0, len(texts), 50):
            self._pace()
            resp = self.client.models.embed_content(model=self.embed_model, contents=texts[i:i + 50])
            out.extend(e.values for e in resp.embeddings)
        return out


# ---------------------------------------------------------------- offline stand-in

_LEXICON: list[tuple[str, str, list[str]]] = [
    # (pattern in the question, metric name for tabledig, aliases)
    (r"cloud", "Cloud services", []),
    (r"licen[sc]", "Licensing", []),
    (r"europe", "Europe net result", ["Europe"]),
    (r"gross (profit|margin)", "Gross profit", []),
    (r"operating (income|profit|margin)|\bebit\b", "Operating income", ["Operating profit", "EBIT"]),
    (r"net (profit|income|margin)|profit after tax|\bpat\b", "Net profit", ["Profit for the year", "PAT"]),
    (r"profit before tax|\bpbt\b", "Profit before tax", []),
    (r"cost of (revenue|sales)|\bcogs\b", "Cost of revenue", ["Cost of sales"]),
    (r"operating expenses|\bopex\b", "Operating expenses", []),
    (r"income tax|tax expense", "Income tax expense", []),
    (r"finance costs?|interest (cost|expense)", "Finance costs", []),
    (r"\bcash\b", "Cash and cash equivalents", []),
    (r"total assets", "Total assets", []),
    (r"borrowings|\bdebt\b", "Total borrowings", ["Debt"]),
    (r"equity", "Total equity", []),
    (r"employees|headcount|staff", "Employees at year end", ["Headcount"]),
    (r"attrition", "Attrition rate", []),
    (r"revenue|turnover|\bsales\b|top line", "Revenue", ["Total revenues", "Revenue from operations"]),
]
_OUT_OF_SCOPE = re.compile(r"forecast|predict|next year|share price|stock price|should i (buy|sell|invest)|"
                           r"target price|will .* (rise|fall|grow)|competitor", re.IGNORECASE)
_WHY = re.compile(r"\bwhy\b|reason|driv|because|explain|cause|what (were|are) the (main )?risks?|risk|dividend|"
                  r"how many .* (engineering|centre|center)|where", re.IGNORECASE)
_CHANGE = re.compile(r"grow|growth|increase|decrease|change|rise|rose|fall|fell|decline|improv|compare|vs\.?|versus", re.IGNORECASE)
_MARGIN = re.compile(r"margin", re.IGNORECASE)
_PERIOD = re.compile(r"\bFY\s?(\d{4})\b|\b(20\d{2})\b", re.IGNORECASE)


def _fmt(v: float, raw: str | None = None) -> str:
    if raw and raw.strip().endswith('%'):
        return raw.strip()
    return f"{v:,.0f}" if float(v).is_integer() else f"{v:,.2f}".rstrip("0").rstrip(".")


class OfflineLLM:
    name = "offline"

    def __init__(self):
        self.usage = {"calls": 0, "input_tokens": 0, "output_tokens": 0}

    def plan(self, question: str) -> dict:
        self.usage["calls"] += 1
        q = question.lower()
        if _OUT_OF_SCOPE.search(question):
            return {"question_type": "out_of_scope", "metrics": [], "computations": [], "search_queries": [],
                    "reason": "Asks for a prediction or advice the report cannot support."}
        metrics: list[dict] = []
        seen = set()
        for pat, name, aliases in _LEXICON:
            if re.search(pat, q) and name not in seen:
                # "operating margin" also needs revenue; "revenue" should not double-match "cost of revenue"
                if name == "Revenue":
                    rest = re.sub(r"cost of (revenue|sales)", " ", q)
                    if not re.search(pat, rest) and not _MARGIN.search(q):
                        continue
                seen.add(name)
                metrics.append({"name": name, "aliases": aliases, "period": None})
        years = [m.group(1) or m.group(2) for m in _PERIOD.finditer(question)]
        period = f"FY{years[0]}" if len(years) == 1 else None
        computations: list[dict] = []
        if _MARGIN.search(question) and metrics:
            base = metrics[0]["name"]
            if base != "Revenue" and "Revenue" not in seen:
                metrics.append({"name": "Revenue", "aliases": ["Total revenues", "Revenue from operations"], "period": None})
            p = period or "latest"
            computations.append({"op": "ratio_pct", "a": {"metric": base, "period": p}, "b": {"metric": "Revenue", "period": p}})
        elif _CHANGE.search(question) and metrics:
            for m in metrics:
                computations.append({"op": "difference", "a": {"metric": m["name"], "period": "latest"},
                                     "b": {"metric": m["name"], "period": "previous"}})
                computations.append({"op": "growth_pct", "a": {"metric": m["name"], "period": "latest"},
                                     "b": {"metric": m["name"], "period": "previous"}})
        elif period:
            for m in metrics:
                m["period"] = period
        wants_text = bool(_WHY.search(question)) or not metrics
        qtype = "mixed" if metrics and wants_text else ("narrative" if wants_text else "numeric")
        return {"question_type": qtype, "metrics": metrics, "computations": computations,
                "search_queries": [question] if wants_text else [], "reason": "rule-based offline plan"}

    def answer(self, question, records, computations, chunks, feedback=""):
        self.usage["calls"] += 1
        found = [r for r in records if r.get("status") == "found"]
        m = _PERIOD.search(question)
        wanted = f"FY{m.group(1) or m.group(2)}" if m and len(_PERIOD.findall(question)) == 1 else None
        parts: list[str] = []

        narrative = None
        if chunks and (not found or _WHY.search(question)):
            qtok = set(tokenize(question))
            for ch in chunks:
                for sent in re.split(r"(?<=[.!?])\s+", ch.text):
                    if len(sent.split()) < 6:
                        continue  # headings and fragments
                    score = len(qtok & set(tokenize(sent))) + min(len(sent), 300) / 1000
                    if score >= 1 and (narrative is None or score > narrative[0]):
                        narrative = (score, sent.strip().rstrip("."), ch.page)
        if narrative:
            parts.append(f"{narrative[1]} [p.{narrative[2]}].")

        done: set[str] = set()
        changes = {}
        for c in computations:
            if c.get("result") is not None and c["op"] in ("difference", "growth_pct"):
                changes.setdefault(c["a"]["metric"], {})[c["op"]] = c
        for metric, ops in changes.items():
            ins = (ops.get("difference") or ops.get("growth_pct"))["inputs"]
            new, old = ins[0], ins[1]
            pages = sorted({p for c in ops.values() for p in c["pages"]})
            verb = "rose" if new["value"] > old["value"] else "fell" if new["value"] < old["value"] else "was unchanged"
            extra = ", ".join(c["display"] for k in ("difference", "growth_pct") if (c := ops.get(k)))
            parts.append(f"{metric} {verb} from {_fmt(old['value'], old.get('raw'))} in {old['column']} to {_fmt(new['value'], new.get('raw'))} in "
                         f"{new['column']} ({extra}) [{'; '.join(f'p.{p}' for p in pages)}].")
            done.add(metric)
        for c in computations:
            if c.get("result") is not None and c["op"] in ("ratio_pct", "ratio"):
                a, b = c["inputs"]
                parts.append(f"{c['a']['metric']} was {_fmt(a['value'])} against {c['b']['metric']} of "
                             f"{_fmt(b['value'])} in {a['column']}, which is {c['display']} "
                             f"[{'; '.join(f'p.{p}' for p in c['pages'])}].")
                done.update({c["a"]["metric"], c["b"]["metric"]})

        shown_any = False
        for r in found:
            if r["attribute"] in done:
                continue
            col = r.get("column") or ""
            if wanted and wanted.lower() not in col.lower().replace(" ", ""):
                continue
            if not wanted and narrative:
                continue  # for "why" questions the figures above are enough
            if not wanted:
                latest = max((x for x in found if x["attribute"] == r["attribute"]),
                             key=lambda x: _period_rank(x.get("column")))
                if latest is not r:
                    continue
            shown_any = True
            parts.append(f"{r['attribute']} was {_fmt(r['value'], r.get('raw_value'))} in {col} [p.{r['page']}].")
        if wanted and found and not shown_any and not done:
            return {"answer": f"The report does not contain {wanted} figures for this.", "refused": True}
        if not parts:
            return {"answer": "The report does not contain enough information to answer this.", "refused": True}
        return {"answer": " ".join(parts), "refused": False}

    def embed(self, texts):
        return None


def make_llm(settings) -> LLM:
    if settings.resolved_llm == "gemini":
        if not settings.api_key:
            raise RuntimeError("Set GEMINI_API_KEY to use the Gemini backend.")
        return GeminiLLM(settings.api_key, settings.model, settings.embed_model,
                         min_interval=settings.min_interval, timeout=settings.request_timeout,
                         plan_model=settings.plan_model)
    return OfflineLLM()
