"""Score the agent against a YAML evaluation set and write JSON plus a Markdown report.

Metrics
  answer accuracy      share of cases answered correctly: required numbers and keywords present, or a
                       correct refusal
  citation precision   of the pages the agent cited, the share that are expected pages
  citation recall      of the expected pages, the share the agent cited (at least one per case counts)
  hallucination rate   share of answered cases whose final answer still contains a figure the verifier
                       could not trace to evidence (should be 0: the agent refuses instead)
  refusal accuracy     share of cases where the agent refused exactly when it should
  self-correction      cases that failed verification once and passed on the retry
"""
from __future__ import annotations

import json
import statistics
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import yaml

from .agent import Agent
from .verify import cited_pages, numbers_in


@dataclass
class CaseScore:
    id: str
    category: str
    question: str
    answer: str
    refused: bool
    should_refuse: bool
    correct: bool
    cited: list[int]
    expected_pages: list[int]
    unsupported: list[str]
    attempts: int
    seconds: float
    missing: list[str]


def _has_number(answer: str, target: float) -> bool:
    for _, v in numbers_in(answer):
        for x in (v, -v):
            if abs(x - target) <= 0.051 or (target and abs(x - target) / abs(target) <= 0.005):
                return True
    return False


def score_case(case: dict, result) -> CaseScore:
    should_refuse = bool(case.get("refuse"))
    missing: list[str] = []
    if should_refuse:
        correct = result.refused
        if not correct:
            missing.append("should have refused")
    elif result.refused:
        correct = False
        missing.append("refused a question the report answers")
    else:
        for n in case.get("numbers", []):
            if not _has_number(result.answer, float(n)):
                missing.append(f"number {n}")
        for k in case.get("keywords", []):
            if k.lower() not in result.answer.lower():
                missing.append(f"keyword '{k}'")
        correct = not missing
    attempts = max([t.get("attempt", 0) for t in result.trace if t["step"] == "answer"] or [0])
    return CaseScore(id=case["id"], category=case.get("category", ""), question=case["question"],
                     answer=result.answer, refused=result.refused, should_refuse=should_refuse, correct=correct,
                     cited=sorted(cited_pages(result.answer)), expected_pages=case.get("pages", []),
                     unsupported=list(result.verdict.get("unsupported_numbers", [])) if not result.refused else [],
                     attempts=attempts, seconds=result.seconds, missing=missing)


def summarize(scores: list[CaseScore]) -> dict:
    n = len(scores)
    answered = [s for s in scores if not s.refused]
    cited = [p for s in answered for p in s.cited]
    precise = [p for s in answered for p in s.cited if not s.expected_pages or p in s.expected_pages]
    with_pages = [s for s in answered if s.expected_pages and not s.should_refuse]
    recall_hits = [s for s in with_pages if set(s.cited) & set(s.expected_pages)]
    by_cat: dict[str, list[CaseScore]] = {}
    for s in scores:
        by_cat.setdefault(s.category, []).append(s)
    pct = lambda a, b: round(100 * a / b, 1) if b else None
    return {
        "cases": n,
        "answer_accuracy": pct(sum(s.correct for s in scores), n),
        "citation_precision": pct(len(precise), len(cited)),
        "citation_recall": pct(len(recall_hits), len(with_pages)),
        "hallucination_rate": pct(sum(bool(s.unsupported) for s in answered), len(answered)),
        "refusal_accuracy": pct(sum(s.refused == s.should_refuse for s in scores), n),
        "self_corrected": sum(1 for s in scores if s.attempts > 1 and not s.refused),
        "median_seconds": round(statistics.median([s.seconds for s in scores]), 2) if scores else None,
        "by_category": {c: pct(sum(x.correct for x in v), len(v)) for c, v in sorted(by_cat.items())},
    }


def run(questions: str | Path, agent: Agent | None = None, out_dir: str | Path = "eval/results") -> dict:
    questions = Path(questions)
    spec = yaml.safe_load(questions.read_text())
    report = questions.parent / spec["report"]
    agent = agent or Agent(report)
    scores = []
    for i, c in enumerate(spec["cases"], 1):
        try:
            sc = score_case(c, agent.ask(c["question"]))
        except Exception as exc:  # one failed call should not lose the whole run
            sc = CaseScore(id=c["id"], category=c.get("category", ""), question=c["question"], answer=f"ERROR: {exc}"[:300],
                           refused=False, should_refuse=bool(c.get("refuse")), correct=False, cited=[],
                           expected_pages=c.get("pages", []), unsupported=[], attempts=0, seconds=0.0, missing=["error"])
        scores.append(sc)
        note = f" {sc.answer}" if sc.missing == ["error"] else ""
        print(f"[{i}/{len(spec['cases'])}] {c['id']} {'pass' if sc.correct else 'FAIL'} ({sc.seconds}s){note}", flush=True)
        errors = [x for x in scores if x.missing == ["error"]]
        if len(scores) == 3 and len(errors) == 3:
            raise SystemExit("Stopping: the first three cases all failed with API errors (see above). "
                             "Check the key, the model name (LEDGERLENS_MODEL) and the quota.")
    summary = summarize(scores)
    summary.update({"llm": agent.llm.name, "table_backend": agent.tables.backend, "usage": agent.llm.usage,
                    "report": spec["report"], "run_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")})
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    tag = agent.llm.name.split(":")[0]
    (out / f"{tag}.json").write_text(json.dumps({"summary": summary, "cases": [s.__dict__ for s in scores]}, indent=2))
    (out / f"{tag}.md").write_text(to_markdown(summary, scores))
    return {"summary": summary, "cases": scores}


def to_markdown(summary: dict, scores: list[CaseScore]) -> str:
    f = lambda v: "n/a" if v is None else f"{v}%"
    lines = [f"# Evaluation results: {summary['llm']}", "",
             f"Run {summary['run_at']} on `{summary['report']}`, {summary['cases']} cases, "
             f"tables via tabledig ({summary['table_backend']}).", "",
             "| Metric | Value |", "|---|---|",
             f"| Answer accuracy | {f(summary['answer_accuracy'])} |",
             f"| Citation precision | {f(summary['citation_precision'])} |",
             f"| Citation recall | {f(summary['citation_recall'])} |",
             f"| Hallucination rate (final answers) | {f(summary['hallucination_rate'])} |",
             f"| Refusal accuracy | {f(summary['refusal_accuracy'])} |",
             f"| Self-corrected after verification | {summary['self_corrected']} |",
             f"| Median latency | {summary['median_seconds']} s |", "",
             "| Category | Accuracy |", "|---|---|"]
    lines += [f"| {c} | {f(v)} |" for c, v in summary["by_category"].items()]
    lines += ["", "| Case | Result | Answer | Missing |", "|---|---|---|---|"]
    for s in scores:
        ans = s.answer.replace("|", "/").replace("\n", " ")
        lines.append(f"| {s.id} | {'pass' if s.correct else 'FAIL'} | {ans[:160]}{'…' if len(ans) > 160 else ''} | "
                     f"{', '.join(s.missing)} |")
    if summary["llm"] == "offline":
        lines += ["", "> Offline mode uses a rule-based stand-in for the LLM. These numbers test the pipeline "
                      "(retrieval, tools, arithmetic, verification), not model quality. Run with "
                      "`GEMINI_API_KEY` set for real results."]
    return "\n".join(lines) + "\n"
