# ledgerlens

**Ask an annual report a question. Get a cited answer whose every number has been checked against the report, or a clear refusal.**

[![CI](https://github.com/Perarulalanloganathan/ledgerlens/actions/workflows/ci.yml/badge.svg)](https://github.com/Perarulalanloganathan/ledgerlens/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![License](https://img.shields.io/badge/license-MIT-green)

**Live demo:** https://ledgerlens-agent.streamlit.app

ledgerlens is a LangGraph agent for financial documents. It combines retrieval over the report's text with
exact table extraction by [tabledig](https://github.com/Perarulalanloganathan/tabledig) (called as a Python
tool or through its MCP server), does all arithmetic in code, and verifies every figure and citation in the
draft answer before showing it. If a figure cannot be traced to the report, the agent retries once with
feedback, then refuses.

```text
$ ledgerlens ask report.pdf "How much did net profit grow from FY2024 to FY2025?"
Net profit rose from 15,675 in FY2024 to 18,375 in FY2025 (+2,700, +17.2%) [p.4].
[verified · offline · 0.07s]

$ ledgerlens ask report.pdf "What will the share price be next year?"
The annual report cannot answer this: it asks for a prediction, advice or information outside the report.
```

## Why

LLMs are fluent with financial text and unreliable with financial numbers: they misread tables, round
inconsistently, do arithmetic in their heads and cite pages that do not contain the figure. In finance a
confident wrong number is worse than no answer. ledgerlens is built around one rule: **the model never
produces a number on its own**. Numbers come from a table extractor or a calculator, and a verifier checks
the final text against them.

## How it works

```mermaid
flowchart LR
    Q[Question] --> P[plan<br/>LLM decides rows,<br/>arithmetic, searches]
    P -->|out of scope| R[refuse]
    P --> G[gather]
    G --> T[tabledig<br/>table rows + page + column<br/>+ confidence + totals check]
    G --> S[hybrid retrieval<br/>BM25 + embeddings, RRF]
    T --> C[compute<br/>calculator, never the LLM]
    S --> C
    C --> A[answer<br/>LLM writes from evidence only,<br/>cites pages]
    A --> V{verify<br/>every number traceable?<br/>every page in evidence?}
    V -->|yes| OK[verified answer]
    V -->|no, first time| A
    V -->|no, again| R
```

| Step | What happens | Why |
|---|---|---|
| **plan** | The LLM returns a JSON plan: question type, table rows to look up (with aliases and period), computations, text searches. | Keeps the model in the role it is good at: understanding the question. |
| **gather** | tabledig finds the rows and returns each value with page, column, match score, a check that totals add up, and a confidence figure. Narrative passages come from BM25 fused with Gemini embeddings. | Tables need exact extraction; prose needs semantic search. |
| **compute** | Growth, differences and margins are calculated in Python from the extracted values. | Removes the most common source of numeric errors. |
| **answer** | The LLM writes two to five sentences from the evidence only, with `[p.N]` after each claim. | Grounded generation with explicit provenance. |
| **verify** | Every number in the draft must match a table value, a computed result or a number in a retrieved passage; every cited page must be one the evidence came from. Then, claim by claim, a table or computed figure must sit in a sentence that names its row, next to its own period, pointing the right way (rose or fell), with a unit the report states. | Catches hallucinated figures, wrong citations, and real numbers attached to the wrong metric or year. |
| **retry / refuse** | A failed draft goes back to the LLM once with specific feedback. A second failure produces a refusal that does not repeat the bad figure. | Prefer "I can't support this" over a confident error. |

## Evaluation

`eval/questions.yaml` holds 25 hand-written cases over the sample report: lookups, specific periods,
year-on-year changes, margins, "why" questions, mixed questions, and questions that should be refused
(forecasts, investment advice, a year the report does not cover, a figure it does not contain).

```bash
ledgerlens eval                 # uses Gemini when GEMINI_API_KEY is set
ledgerlens --llm offline eval   # deterministic, no key needed
```

| Metric | Definition |
|---|---|
| Answer accuracy | Required figures and phrases present, or a correct refusal |
| Citation precision | Cited pages that actually support the answer |
| Citation recall | Cases citing at least one supporting page |
| Hallucination rate | Answered cases whose final text contains an untraceable figure |
| Refusal accuracy | Refused exactly when it should |
| Self-corrected | Cases that failed verification once and passed on retry |

**Results.** Full per-case tables are written to `eval/results/`.

| Run | Accuracy | Citation precision | Citation recall | Hallucination | Refusal |
|---|---|---|---|---|---|
| Gemini (`gemini-3.6-flash`, planner `gemini-3.5-flash-lite`) | 100% (25/25) | 85.3% | 100% | 0% | 100% |
| Offline stand-in | 100% | 100% | 100% | 0% | 100% |

> **Read the offline row carefully.** Offline mode replaces the LLM with deterministic rules written
> alongside this question set. It proves the pipeline (extraction, retrieval, arithmetic, verification,
> refusal) works end to end and guards it in CI. It says nothing about model quality. The Gemini row is the
> real measurement.
>
> **Gemini run, honestly.** The first full run scored 88% (22/25). Three cases failed: P3 (a segment revenue
> figure was refused although the report has it) and C1 and C4 (the answer gave only the percentage change,
> not the absolute change). I changed the planner prompt to request both changes and to treat segment rows as
> table lookups, then re-ran the failed cases: 25/25. Because the prompt was tuned against these same 25
> questions, read this as a regression suite, not an independent benchmark. No final answer contained an
> untraceable number.

The evaluation already earned its keep: an early run showed the agent answering "What was the CEO's
salary?" (not in the report) instead of refusing. The cause was the tokenizer turning "CEO's" into
"ceo" + "s", and the stray "s" matching "Chair's". It is fixed and covered by a test.

## Quick start

```bash
git clone https://github.com/Perarulalanloganathan/ledgerlens && cd ledgerlens
pip install -e ".[api,demo,dev]"
export GEMINI_API_KEY=...          # free key from https://aistudio.google.com/apikey (optional)

ledgerlens ask eval/northwind_annual_report_fy2025.pdf "What was the operating margin in FY2025?"
ledgerlens ask your_report.pdf "Why did revenue grow?" --json   # full trace, evidence and verdict
streamlit run app/streamlit_app.py                               # demo UI
uvicorn ledgerlens.api:app --port 8000                           # HTTP API
pytest -q                                                        # 35 tests, no key needed
```

### Using tabledig over MCP

```bash
ledgerlens --tables mcp ask report.pdf "What was net profit in FY2025?"
```

The agent starts `tabledig-mcp` as a stdio MCP server and calls its `extract_attributes` tool. A test checks
that the MCP path and the direct Python path return identical records.

### API

```bash
curl -F question="What was net profit in FY2025?" -F file=@report.pdf localhost:8000/ask
```

Returns the answer, `verified` / `refused` flags, the plan, table records, computations, passages, the
verifier's verdict and a timed trace of every step.

### Docker

```bash
docker build -t ledgerlens .
docker run -p 8000:8000 -e GEMINI_API_KEY=... ledgerlens                       # API
docker run -p 8501:8501 ledgerlens streamlit run app/streamlit_app.py --server.address 0.0.0.0
```

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `GEMINI_API_KEY` | | Enables the Gemini backend |
| `LEDGERLENS_LLM` | `auto` | `gemini`, `offline`, or `auto` (Gemini if a key is set) |
| `LEDGERLENS_MODEL` | `gemini-3.6-flash` | Generation model; change if Google renames it |
| `LEDGERLENS_EMBED_MODEL` | `gemini-embedding-001` | Embedding model for dense retrieval |
| `LEDGERLENS_TABLE_BACKEND` | `direct` | `direct` or `mcp` |
| `LEDGERLENS_TOP_K` | `4` | Passages passed to the answer step |
| `LEDGERLENS_MAX_ATTEMPTS` | `2` | Answer attempts before refusing |
| `LEDGERLENS_MIN_INTERVAL` | `0` | Seconds between Gemini calls (set about 6 on the free tier) |
| `LEDGERLENS_TIMEOUT` | `60` | Timeout per Gemini request, in seconds |

## Project layout

```text
src/ledgerlens/
  agent.py      LangGraph graph: plan → gather → compute → answer → verify → retry/refuse
  llm.py        Gemini backend and the deterministic offline stand-in (same interface)
  prompts.py    planner and answer prompts
  tools.py      tabledig tool (direct or MCP) and the calculator
  retrieve.py   BM25 + embedding hybrid retrieval with reciprocal rank fusion
  verify.py     number and citation verification
  ingest.py     PDF to page-numbered chunks
  evaluate.py   metrics and reports
  api.py        FastAPI service
  cli.py        `ledgerlens ask` / `ledgerlens eval`
app/            Streamlit demo
eval/           sample report generator, question set, results
tests/          unit, behaviour and evaluation tests
```

## Design decisions

- **No numbers from the model.** Values come from tabledig or the calculator; the verifier enforces it.
- **Refusal is a feature.** Out-of-scope questions skip the tools entirely, and unverifiable drafts become
  refusals. Refusal accuracy is a first-class metric.
- **Every step is inspectable.** The trace records the plan, which rows were found or missing, which
  passages were used, each computation and the verifier's verdict, with timings.
- **Testable without a key.** The offline stand-in keeps CI fast and free, while the Gemini evaluation can
  be run by hand from GitHub Actions (`workflow_dispatch`) using a repository secret.

## Limitations

- The sample report is fictional and small. Real reports are longer and messier; add your own cases to
  `eval/questions.yaml` and run the evaluation on them.
- The verifier checks that each figure is traceable and tied to the right row, period, direction and unit,
  not that the sentence around it is a fair interpretation. A correct number in a misleading sentence
  (for example selective framing) would pass. The binding check is deliberately conservative: when a
  sentence gives no clear period for a figure ("from FY2024 to FY2025, profit rose from 15,675 to 18,375"),
  it is not guessed at, so a swap in that phrasing is not caught. Numbers that appear in retrieved prose
  are checked for existence only.
- **No independent test on a real report yet.** All 25 cases use one small fictional report and the planner
  prompt was tuned against them. A held-out set on a real public annual report is the next step: put the
  PDF and a `questions.yaml` (same format, hand-checked against the PDF, written before running anything)
  in a new folder and run `ledgerlens eval --questions eval/<folder>/questions.yaml --out eval/<folder>/results`.
- Charts and images inside PDFs are not read.

## Related

- [tabledig](https://github.com/Perarulalanloganathan/tabledig): the table extractor this agent uses
- [Portfolio](https://perarulalanloganathan.github.io)

MIT licensed.
