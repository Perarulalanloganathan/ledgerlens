"""Claim-level verification: a real number attached to the wrong metric, period, direction or unit must fail."""
import json
from pathlib import Path

import pytest

from ledgerlens import Agent, Settings
from ledgerlens.verify import check_claims, verify

ROOT = Path(__file__).parents[1]
REPORT = ROOT / "eval" / "northwind_annual_report_fy2025.pdf"


@pytest.fixture(scope="module")
def agent():
    return Agent(REPORT, settings=Settings(llm="offline"))


@pytest.fixture(scope="module")
def evidence(agent):
    r = agent.ask("How much did net profit grow from FY2024 to FY2025?")
    return r.records, r.chunks, r.computations


GOOD = [
    "Net profit rose from 15,675 in FY2024 to 18,375 in FY2025 (+2,700, +17.2%) [p.4].",
    "Net profit in FY2025 was 18,375, up from 15,675 in FY2024, a rise of 2,700 or 17.2% [p.4].",
    "Net profit was 18,375 in FY2025 [p.4]. It rose 17.2% from 15,675 in FY2024 [p.4].",
    "From FY2024 to FY2025, net profit rose from 15,675 to 18,375 [p.4].",
    "In FY2025 net profit was 18,375 [p.4].",
    "Net profit was 18,375 thousand in FY2025 [p.4].",
]
BAD = [
    ("swapped periods", "Net profit rose from 18,375 in FY2024 to 15,675 in FY2025 (+17.2%) [p.4].", "stated next to"),
    ("wrong period", "Net profit was 15,675 in FY2025 [p.4].", "stated next to"),
    ("wrong metric", "Revenue was 18,375 in FY2025 [p.4].", "not a value of the row"),
    ("wrong direction", "Net profit fell by 2,700 (17.2%) [p.4].", "opposite"),
    ("wrong unit", "Net profit was 18,375 million in FY2025 [p.4].", "the report states"),
]


@pytest.mark.parametrize("text", GOOD)
def test_correct_phrasings_pass(evidence, text):
    assert verify(text, False, *evidence).ok


@pytest.mark.parametrize("name,text,reason", BAD, ids=[b[0] for b in BAD])
def test_misattributed_figures_fail(evidence, name, text, reason):
    v = verify(text, False, *evidence)
    assert not v.ok and not v.unsupported_numbers  # every number is real; the binding is wrong
    assert any(reason in m for m in v.misattributed)
    assert "wrong metric, period, direction or unit" in v.feedback()


def test_recorded_gemini_answers_are_not_flagged(agent):
    """The 21 real model answers from eval/results/gemini.json must still pass, tested with no passages
    to hide behind, so the new check cannot start refusing answers that were right."""
    cases = json.loads((ROOT / "eval" / "results" / "gemini.json").read_text())["cases"]
    recs, comps = [], []
    for c in cases:
        r = agent.ask(c["question"])
        recs += r.records
        comps += r.computations
    flagged = {c["id"]: check_claims(c["answer"], recs, [], comps) for c in cases if not c["refused"]}
    assert {k: v for k, v in flagged.items() if v} == {}
