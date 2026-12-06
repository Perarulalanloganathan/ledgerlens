"""Command line: ``ledgerlens ask report.pdf "question"`` and ``ledgerlens eval``."""
from __future__ import annotations

import argparse
import json
import os
import sys


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="ledgerlens", description="Cited, verified answers from annual reports.")
    p.add_argument("--llm", choices=["auto", "gemini", "offline"], help="LLM backend (default: auto)")
    p.add_argument("--tables", choices=["direct", "mcp"], help="how to reach tabledig (default: direct)")
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("ask", help="ask one question")
    a.add_argument("pdf")
    a.add_argument("question")
    a.add_argument("--json", action="store_true", help="print the full result, including the agent trace")
    e = sub.add_parser("eval", help="run the evaluation set")
    e.add_argument("--questions", default="eval/questions.yaml")
    e.add_argument("--out", default="eval/results")
    e.add_argument("--rerun-failed", action="store_true", help="with --resume: also re-run cases that failed, keep only the passes")
    e.add_argument("--resume", action="store_true", help="keep completed cases from the previous run and do the rest")
    args = p.parse_args(argv)

    if args.llm:
        os.environ["LEDGERLENS_LLM"] = args.llm
    if args.tables:
        os.environ["LEDGERLENS_TABLE_BACKEND"] = args.tables

    from .agent import Agent
    from .evaluate import run

    if args.cmd == "ask":
        r = Agent(args.pdf).ask(args.question)
        if args.json:
            print(json.dumps(r.as_dict(), indent=2, default=str))
        else:
            status = "refused" if r.refused else ("verified" if r.verified else "unverified")
            print(r.answer)
            print(f"\n[{status} · {r.llm} · {r.seconds}s]", file=sys.stderr)
        return 0
    out = run(args.questions, out_dir=args.out, resume=args.resume, rerun_failed=args.rerun_failed)
    s = out["summary"]
    print(f"{s['llm']}: accuracy {s['answer_accuracy']}% · citation precision {s['citation_precision']}% · "
          f"recall {s['citation_recall']}% · hallucination {s['hallucination_rate']}% · "
          f"refusal {s['refusal_accuracy']}% · not run {s['not_run']} · report in {args.out}/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
