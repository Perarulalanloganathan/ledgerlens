import shutil
from pathlib import Path

import pytest

from ledgerlens import Agent, Settings
from ledgerlens.ingest import load_pdf
from ledgerlens.llm import OfflineLLM
from ledgerlens.retrieve import Retriever, tokenize
from ledgerlens.tools import TableTool, compute, pick
from ledgerlens.verify import cited_pages, numbers_in, verify

REPORT = Path(__file__).parents[1] / "eval" / "northwind_annual_report_fy2025.pdf"


@pytest.fixture(scope="module")
def agent():
    return Agent(REPORT, settings=Settings(llm="offline"))


# ---------------------------------------------------------------- building blocks

def test_ingest_keeps_page_numbers():
    doc = load_pdf(REPORT)
    assert len(doc.pages) == 5
    assert {c.page for c in doc.chunks} == {1, 2, 3, 4, 5}
    assert all(c.text for c in doc.chunks)


def test_tokenizer_drops_possessive_fragments():
    assert "s" not in tokenize("the CEO's salary")


def test_retrieval_finds_the_reason_passage():
    hits = Retriever(load_pdf(REPORT)).search(["why did cloud services revenue increase"], k=3)
    assert any("migrations" in c.text for c, _ in hits)


def test_table_tool_reads_values_with_pages():
    recs = TableTool("direct").lookup(REPORT, [__import__("ledgerlens.tools", fromlist=["Metric"]).Metric("Net profit")])
    latest = pick(recs, "Net profit", "latest")
    assert latest["value"] == 18375 and latest["page"] == 4 and latest["column"] == "FY2025"
    assert pick(recs, "Net profit", "previous")["value"] == 15675


@pytest.mark.parametrize("op,a,b,expected", [
    ("growth_pct", 18375, 15675, 17.22), ("difference", 9500, 14000, -4500),
    ("ratio_pct", 25480, 131950, 19.31), ("growth_pct", 1, 0, None),
])
def test_calculator(op, a, b, expected):
    assert compute(op, a, b) == expected


def test_number_and_citation_parsing():
    text = "Revenue was 131,950 in FY2025 [p.3]; the loss was (1,234.5) [p.3, p.4] and margin 19.3%."
    assert [v for _, v in numbers_in(text)] == [131950, -1234.5, 19.3]
    assert cited_pages(text) == {3, 4}


# ---------------------------------------------------------------- verification

class _Chunk:
    def __init__(self, page, text):
        self.page, self.text, self.id = page, text, "C1"


RECORDS = [{"attribute": "Revenue", "status": "found", "value": 131950.0, "page": 3, "column": "FY2025"}]


def test_verifier_accepts_traceable_answer():
    assert verify("Revenue was 131,950 in FY2025 [p.3].", False, RECORDS, [], []).ok


def test_verifier_flags_invented_figure():
    v = verify("Revenue was 140,000 in FY2025 [p.3].", False, RECORDS, [], [])
    assert not v.ok and v.unsupported_numbers == ["140,000"]


def test_verifier_flags_citation_to_page_without_evidence():
    v = verify("Revenue was 131,950 in FY2025 [p.9].", False, RECORDS, [], [])
    assert not v.ok and v.bad_citations == [9]


def test_verifier_requires_a_citation():
    assert verify("Revenue was 131,950.", False, RECORDS, [], []).missing_citation


def test_verifier_accepts_numbers_from_retrieved_text():
    chunk = _Chunk(1, "We ended the year with 1,240 employees.")
    assert verify("The company had 1,240 employees [p.1].", False, [], [chunk], []).ok


# ---------------------------------------------------------------- agent behaviour

class LyingLLM(OfflineLLM):
    """Always adds a figure that is not in the report."""

    def answer(self, *args, **kwargs):
        res = super().answer(*args, **kwargs)
        if not res["refused"]:
            res["answer"] += " Analysts expect 250,000 next year [p.3]."
        return res


class LearnsLLM(OfflineLLM):
    """Hallucinates on the first attempt, then follows the verifier's feedback."""

    def answer(self, question, records, computations, chunks, feedback=""):
        res = super().answer(question, records, computations, chunks, feedback)
        if not feedback and not res["refused"]:
            res["answer"] += " Revenue was 999,999 [p.3]."
        return res


def test_agent_refuses_rather_than_return_a_hallucination():
    a = Agent(REPORT, settings=Settings(llm="offline"), llm=LyingLLM())
    r = a.ask("What was total revenue in FY2025?")
    assert r.refused and "250,000" not in r.answer
    assert [t["step"] for t in r.trace] == ["plan", "gather", "compute", "answer", "verify", "answer", "verify", "refuse"]


def test_agent_self_corrects_after_feedback():
    a = Agent(REPORT, settings=Settings(llm="offline"), llm=LearnsLLM())
    r = a.ask("What was total revenue in FY2025?")
    assert r.verified and "999,999" not in r.answer and "131,950" in r.answer
    assert sum(t["step"] == "answer" for t in r.trace) == 2


def test_out_of_scope_skips_tools(agent):
    r = agent.ask("What will the share price be next year?")
    assert r.refused and [t["step"] for t in r.trace] == ["plan", "refuse"]


def test_growth_answer_uses_calculator(agent):
    r = agent.ask("How much did net profit grow from FY2024 to FY2025?")
    assert r.verified and "+17.2%" in r.answer and "[p.4]" in r.answer


@pytest.mark.skipif(shutil.which("tabledig-mcp") is None, reason="tabledig MCP server not installed")
def test_mcp_backend_matches_direct_backend():
    from ledgerlens.tools import Metric

    direct = TableTool("direct").lookup(REPORT, [Metric("Operating income")])
    via_mcp = TableTool("mcp").lookup(REPORT, [Metric("Operating income")])
    key = lambda rs: sorted((r["column"], r["value"], r["page"]) for r in rs if r["status"] == "found")
    assert key(direct) == key(via_mcp)


def test_api_answers_and_rejects_non_pdf(monkeypatch):
    monkeypatch.setenv("LEDGERLENS_LLM", "offline")
    from fastapi.testclient import TestClient

    from ledgerlens.api import app

    client = TestClient(app)
    assert client.get("/health").json()["status"] == "ok"
    body = client.post("/ask", data={"question": "What was net profit for FY2025?"}).json()
    assert "18,375" in body["answer"] and body["verified"]
    bad = client.post("/ask", data={"question": "anything"}, files={"file": ("x.pdf", b"nope", "application/pdf")})
    assert bad.status_code == 415


def test_gemini_backend_with_mocked_client():
    """Exercises the real GeminiLLM code path (prompting, JSON parsing, usage, embeddings) without network."""
    import json
    from types import SimpleNamespace as NS

    from ledgerlens.llm import GeminiLLM

    llm = GeminiLLM("fake-key", "gemini-3.6-flash", "gemini-embedding-001")
    plan = {"question_type": "numeric", "metrics": [{"name": "Net profit", "aliases": [], "period": "latest"}],
            "computations": [], "search_queries": []}

    def generate(model, contents, config):
        if "TABLE:" in contents:
            return NS(text=json.dumps({"answer": "Net profit was 18,375 in FY2025 [p.4].", "refused": False}),
                      usage_metadata=NS(prompt_token_count=300, candidates_token_count=20))
        return NS(text="```json\n" + json.dumps(plan) + "\n```", usage_metadata=NS(prompt_token_count=80, candidates_token_count=40))

    llm.client.models.generate_content = generate
    llm.client.models.embed_content = lambda model, contents: NS(embeddings=[NS(values=[1.0, 0.0]) for _ in contents])
    r = Agent(REPORT, settings=Settings(llm="gemini"), llm=llm).ask("What was net profit?")
    assert r.verified and r.usage == {"calls": 2, "input_tokens": 380, "output_tokens": 60}
    assert len(llm.embed(["x"] * 120)) == 120


def test_retrieval_falls_back_to_keywords_when_embeddings_fail():
    def broken(texts):
        raise RuntimeError("429 quota")

    hits = Retriever(load_pdf(REPORT), embed=broken).search(["why did cloud services revenue increase"], k=3)
    assert any("migrations" in c.text for c, _ in hits)
