"""The LangGraph agent: plan -> gather -> compute -> answer -> verify, with one retry before refusing.

    plan     the LLM decides which table rows, which arithmetic and which text searches it needs
    gather   tabledig reads the table rows; hybrid retrieval finds narrative passages
    compute  a calculator does every piece of arithmetic (the LLM never does)
    answer   the LLM writes a cited answer from that evidence only
    verify   every number and citation is checked against the evidence; failures go back to
             answer once with feedback, then the agent refuses rather than guess
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TypedDict

from langgraph.graph import END, StateGraph

from .config import Settings
from .ingest import Document, load_pdf
from .llm import LLM, make_llm
from .retrieve import Retriever
from .tools import Metric, TableTool, compute, pick
from .verify import verify

_OP_LABEL = {"growth_pct": "change", "difference": "change", "ratio_pct": "as a share of", "ratio": "ratio to"}


class State(TypedDict, total=False):
    question: str
    plan: dict
    records: list[dict]
    chunks: list
    computations: list[dict]
    answer: str
    refused: bool
    verdict: dict
    attempts: int
    feedback: str
    trace: list[dict]


@dataclass
class Result:
    question: str
    answer: str
    refused: bool
    verified: bool
    plan: dict
    records: list[dict]
    chunks: list
    computations: list[dict]
    verdict: dict
    trace: list[dict]
    seconds: float
    llm: str
    usage: dict

    def as_dict(self) -> dict:
        d = {k: v for k, v in self.__dict__.items() if k != "chunks"}
        d["chunks"] = [{"id": c.id, "page": c.page, "text": c.text} for c in self.chunks]
        return d


def _display(op: str, value: float, a: dict, b: dict | None) -> str:
    if op in ("growth_pct", "ratio_pct"):
        return f"{value:+.1f}%" if op == "growth_pct" else f"{value:.1f}%"
    if op == "difference":
        unit = " points" if str((a or {}).get("raw_value", "")).strip().endswith("%") else ""
        txt = f"{value:+,.0f}" if float(value).is_integer() else f"{value:+,.2f}".rstrip("0").rstrip(".")
        return txt + unit
    return f"{value:,.2f}"


class Agent:
    def __init__(self, pdf: str | Path, settings: Settings | None = None, llm: LLM | None = None,
                 table_tool: TableTool | None = None):
        self.settings = settings or Settings()
        self.llm = llm or make_llm(self.settings)
        self.doc: Document = load_pdf(pdf)
        self.retriever = Retriever(self.doc, embed=self.llm.embed)
        self.tables = table_tool or TableTool(self.settings.table_backend)
        self.graph = self._build()

    # ------------------------------------------------------------------ nodes
    def _log(self, state: State, step: str, t0: float, **detail: Any) -> list[dict]:
        return state.get("trace", []) + [{"step": step, "ms": round((time.perf_counter() - t0) * 1000), **detail}]

    def _plan(self, state: State) -> State:
        t0 = time.perf_counter()
        plan = self.llm.plan(state["question"])
        plan.setdefault("metrics", [])
        plan.setdefault("computations", [])
        plan.setdefault("search_queries", [])
        return {"plan": plan, "attempts": 0, "feedback": "",
                "trace": self._log(state, "plan", t0, question_type=plan.get("question_type"),
                                   metrics=[m["name"] for m in plan["metrics"]],
                                   computations=[c["op"] for c in plan["computations"]],
                                   searches=plan["search_queries"])}

    def _gather(self, state: State) -> State:
        t0 = time.perf_counter()
        plan = state["plan"]
        metrics = [Metric(m["name"], m.get("aliases") or [], m.get("period")) for m in plan["metrics"]]
        records = self.tables.lookup(self.doc.path, metrics) if metrics else []
        queries = list(plan["search_queries"])
        chunks = [c for c, _ in self.retriever.search(queries, k=self.settings.top_k)] if queries else []
        found = [r for r in records if r.get("status") == "found"]
        return {"records": records, "chunks": chunks,
                "trace": self._log(state, "gather", t0, backend=self.tables.backend,
                                   table_hits=len(found),
                                   not_found=sorted({r["attribute"] for r in records if r.get("status") != "found"}),
                                   passages=[f"{c.id} p.{c.page}" for c in chunks])}

    def _compute(self, state: State) -> State:
        t0 = time.perf_counter()
        out = []
        for c in state["plan"]["computations"]:
            a = pick(state["records"], c["a"]["metric"], c["a"].get("period"))
            b = pick(state["records"], c["b"]["metric"], c["b"].get("period")) if c.get("b") else None
            if not a or (c.get("b") and not b):
                out.append({**c, "result": None, "label": f"{c['op']} of {c['a']['metric']}", "display": "n/a", "pages": []})
                continue
            result = compute(c["op"], float(a["value"]), float(b["value"]) if b else None)
            if c["op"] in ("growth_pct", "difference"):
                label = f"{c['a']['metric']} {_OP_LABEL[c['op']]} from {b['column']} to {a['column']}"
            else:
                label = f"{c['a']['metric']} {_OP_LABEL[c['op']]} {c['b']['metric']} in {a['column']}"
            pages = sorted({int(x["page"]) for x in (a, b) if x and x.get("page")})
            out.append({**c, "result": result, "label": label,
                        "display": _display(c["op"], result, a, b) if result is not None else "n/a", "pages": pages,
                        "inputs": [{"metric": x["attribute"], "column": x.get("column"), "value": x["value"], "raw": x.get("raw_value")} for x in (a, b) if x]})
        return {"computations": out,
                "trace": self._log(state, "compute", t0, results=[f"{c['label']} = {c['display']}" for c in out])}

    def _answer(self, state: State) -> State:
        t0 = time.perf_counter()
        res = self.llm.answer(state["question"], state["records"], state["computations"], state["chunks"],
                              state.get("feedback", ""))
        attempts = state.get("attempts", 0) + 1
        return {"answer": str(res.get("answer", "")).strip(), "refused": bool(res.get("refused")), "attempts": attempts,
                "trace": self._log(state, "answer", t0, attempt=attempts, refused=bool(res.get("refused")))}

    def _verify(self, state: State) -> State:
        t0 = time.perf_counter()
        v = verify(state["answer"], state["refused"], state["records"], state["chunks"], state["computations"])
        return {"verdict": v.as_dict(), "feedback": "" if v.ok else v.feedback(),
                "trace": self._log(state, "verify", t0, **v.as_dict())}

    def _refuse(self, state: State) -> State:
        t0 = time.perf_counter()
        if state.get("plan", {}).get("question_type") == "out_of_scope":
            text = ("The annual report cannot answer this: it asks for a prediction, advice or information outside "
                    "the report. I can answer questions about what the report states.")
        else:
            v = state.get("verdict") or {}
            if v.get("unsupported_numbers"):
                why = "my draft contained figures I could not trace to the report"
            elif v.get("misattributed"):
                why = "my draft attached figures to the wrong metric, period or direction"
            elif v.get("bad_citations") or v.get("missing_citation"):
                why = "my draft could not be tied to the right pages of the report"
            else:
                why = "no supporting evidence was found"
            text = f"I could not produce an answer that is fully supported by the report ({why}), so I am not giving one."
        return {"answer": text, "refused": True,
                "verdict": {"ok": True, "unsupported_numbers": [], "bad_citations": [], "missing_citation": False,
                            "misattributed": []},
                "trace": self._log(state, "refuse", t0)}

    # ------------------------------------------------------------------ graph
    def _build(self):
        g = StateGraph(State)
        g.add_node("plan", self._plan)
        g.add_node("gather", self._gather)
        g.add_node("compute", self._compute)
        g.add_node("answer", self._answer)
        g.add_node("verify", self._verify)
        g.add_node("refuse", self._refuse)
        g.set_entry_point("plan")
        g.add_conditional_edges("plan", lambda s: "refuse" if s["plan"].get("question_type") == "out_of_scope" else "gather",
                                {"refuse": "refuse", "gather": "gather"})
        g.add_edge("gather", "compute")
        g.add_edge("compute", "answer")
        g.add_edge("answer", "verify")

        def after_verify(s: State) -> str:
            if s["verdict"]["ok"]:
                return "done"
            return "retry" if s.get("attempts", 0) < self.settings.max_attempts else "refuse"

        g.add_conditional_edges("verify", after_verify, {"done": END, "retry": "answer", "refuse": "refuse"})
        g.add_edge("refuse", END)
        return g.compile()

    # ------------------------------------------------------------------ public
    def ask(self, question: str) -> Result:
        t0 = time.perf_counter()
        before = dict(self.llm.usage)
        s = self.graph.invoke({"question": question, "trace": []})
        usage = {k: self.llm.usage[k] - before.get(k, 0) for k in self.llm.usage}
        return Result(question=question, answer=s.get("answer", ""), refused=bool(s.get("refused")),
                      verified=bool(s.get("verdict", {}).get("ok")) and not s.get("refused"),
                      plan=s.get("plan", {}), records=s.get("records", []), chunks=s.get("chunks", []),
                      computations=s.get("computations", []), verdict=s.get("verdict", {}),
                      trace=s.get("trace", []), seconds=round(time.perf_counter() - t0, 3),
                      llm=self.llm.name, usage=usage)
