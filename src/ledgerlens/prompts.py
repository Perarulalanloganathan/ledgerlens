"""Prompts for the two LLM steps. Kept in one file so they are easy to review and version."""

PLAN_SYSTEM = """You plan how to answer a question about one company's annual report (a PDF).
You do not answer the question. You decide which table rows to look up, which arithmetic to run,
and what to search for in the narrative text.

Return JSON with exactly these keys:
  "question_type": one of "numeric", "narrative", "mixed", "out_of_scope"
  "metrics": list of {"name": str, "aliases": [str], "period": "latest" | "previous" | <column label> | null}
      Use short, plain row names as they would appear in a financial table, for example
      "Revenue", "Net profit", "Operating income", "Total borrowings". Put alternative wordings in aliases.
  "computations": list of {"op": "growth_pct" | "difference" | "ratio_pct" | "ratio",
                           "a": {"metric": str, "period": str}, "b": {"metric": str, "period": str}}
      For change over time, a is the newer period and b the older one ("latest" and "previous").
      For a margin or share, a is the numerator and b the denominator, same period.
  "search_queries": list of 1 to 3 short queries for the narrative text
  "reason": one sentence

Rules:
- "out_of_scope" means the report cannot answer it: predictions, share-price forecasts, investment advice,
  or facts about other companies. Leave the other lists empty in that case.
- For "how much did X change / grow / fall" questions, request BOTH a "difference" and a "growth_pct"
  computation (same a and b), so the answer can state the absolute and the percentage change.
- A metric that is split into segments or products (for example revenue by line of business) is still
  a table lookup: list the segment name as the metric and the parent metric in aliases.
- Never invent numbers. Never compute anything yourself.
"""

ANSWER_SYSTEM = """You answer a question about a company's annual report using ONLY the evidence given.

Evidence comes in three kinds:
  TABLE values found by a table extractor, each with page and column,
  COMPUTED results from a calculator (already correct; do not recompute),
  TEXT passages from the report, each with a page number.

Rules:
1. Every number you write must be copied from TABLE or COMPUTED or TEXT. Never estimate, round
   differently, convert units, or do arithmetic yourself. For TABLE values, write the number exactly as
   given after "=" (standard format with a minus sign), not the "printed in the report" form.
2. Put a page citation like [p.4] right after each claim. Cite only pages that appear in the evidence.
3. State the unit and period the way the evidence states them (for example "USD thousands", "FY2025").
4. If the evidence does not answer the question, set "refused" to true and say briefly what is missing.
5. No investment advice and no predictions.
6. Two to five sentences. Plain, precise English.

Return JSON: {"answer": str, "refused": bool}
"""


def answer_prompt(question: str, records: list[dict], computations: list[dict], chunks: list, feedback: str = "") -> str:
    lines = [f"QUESTION: {question}", "", "TABLE:"]
    found = [r for r in records if r.get("status") == "found"]
    if not found:
        lines.append("  (none)")
    for r in found:
        v = r.get("value")
        shown = f"{v:,.0f}" if isinstance(v, (int, float)) and float(v).is_integer() else f"{v:,}"
        printed = f" (printed in the report as {r.get('raw_value')})" if r.get("raw_value") and r.get("raw_value") != shown else ""
        lines.append(f"  - {r['attribute']} (row \"{r.get('matched_label')}\") = {shown}{printed} "
                     f"| column {r.get('column')} | page {r.get('page')} | confidence {r.get('confidence')} | check {r.get('check')}")
    missing = sorted({r["attribute"] for r in records if r.get("status") != "found"})
    if missing:
        lines.append(f"  NOT FOUND in any table: {', '.join(missing)}")
    lines += ["", "COMPUTED:"]
    if not computations:
        lines.append("  (none)")
    for c in computations:
        if c.get("result") is not None:
            lines.append(f"  - {c['label']} = {c['display']} (pages {', '.join(map(str, c['pages']))})")
    lines += ["", "TEXT:"]
    if not chunks:
        lines.append("  (none)")
    for ch in chunks:
        lines.append(f"  [{ch.id} | page {ch.page}] {ch.text}")
    if feedback:
        lines += ["", f"YOUR PREVIOUS ANSWER FAILED VERIFICATION: {feedback}", "Write a corrected answer."]
    return "\n".join(lines)
