from pathlib import Path

from ledgerlens import Agent, Settings
from ledgerlens.evaluate import run

ROOT = Path(__file__).parents[1]


def test_offline_pipeline_meets_floor(tmp_path):
    """A regression guard for the plumbing. The floor is below 100% so legitimate changes have room."""
    agent = Agent(ROOT / "eval" / "northwind_annual_report_fy2025.pdf", settings=Settings(llm="offline"))
    s = run(ROOT / "eval" / "questions.yaml", agent=agent, out_dir=tmp_path)["summary"]
    assert s["hallucination_rate"] == 0
    assert s["answer_accuracy"] >= 90
    assert s["refusal_accuracy"] >= 95
    assert (tmp_path / "offline.md").exists()
