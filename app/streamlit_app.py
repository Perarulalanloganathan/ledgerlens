"""Streamlit demo: ask the sample report (or your own PDF) and see every step the agent took."""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "eval" / "northwind_annual_report_fy2025.pdf"
RESULTS = ROOT / "eval" / "results"

# A key in Streamlit secrets switches the demo from the offline stand-in to Gemini.
try:
    if "GEMINI_API_KEY" in st.secrets and not os.environ.get("GEMINI_API_KEY"):
        os.environ["GEMINI_API_KEY"] = st.secrets["GEMINI_API_KEY"]
except Exception:  # no secrets file locally
    pass

from ledgerlens import Agent, Settings  # noqa: E402

st.set_page_config(page_title="ledgerlens · verified answers from annual reports", page_icon="🔎", layout="wide")
st.markdown("""
<style>
.block-container{padding-top:2rem;max-width:1180px}
.badge{display:inline-block;padding:.15rem .6rem;border-radius:999px;font-size:.8rem;font-weight:600;margin-right:.4rem}
.ok{background:#3ddc9722;color:#3ddc97;border:1px solid #3ddc9766}
.no{background:#ffb34722;color:#ffb347;border:1px solid #ffb34766}
.bad{background:#ff6b6b22;color:#ff6b6b;border:1px solid #ff6b6b66}
.answer{font-size:1.1rem;line-height:1.65;padding:1rem 1.2rem;border:1px solid #6c63ff55;border-radius:12px;background:#12121a}
.step{font-family:ui-monospace,Menlo,monospace;font-size:.85rem;padding:.35rem 0;border-bottom:1px solid #23233a}
</style>""", unsafe_allow_html=True)

settings = Settings()
mode = settings.resolved_llm

with st.sidebar:
    st.header("Report")
    choice = st.radio("Source", ["Sample: Northwind Labs FY2025 (fictional)", "Upload a PDF"], label_visibility="collapsed")
    pdf_path = SAMPLE
    if choice.startswith("Upload"):
        up = st.file_uploader("Annual report PDF", type=["pdf"])
        if up:
            data = up.getvalue()
            pdf_path = Path(tempfile.gettempdir()) / (hashlib.sha1(data).hexdigest()[:16] + ".pdf")
            pdf_path.write_bytes(data)
        else:
            st.info("Upload a PDF to continue, or switch back to the sample.")
            st.stop()
    st.header("Engine")
    if mode == "gemini":
        st.success(f"Gemini · {settings.model}")
    else:
        st.warning("Offline mode: a rule-based stand-in for the LLM, tuned to the sample report. "
                   "Add GEMINI_API_KEY to the app's secrets for the real model.")
    st.caption("Tables are read by [tabledig](https://github.com/Perarulalanloganathan/tabledig); "
               "arithmetic by a calculator; every figure is checked before it is shown.")


@st.cache_resource(show_spinner="Reading the report…")
def get_agent(path: str, llm: str) -> Agent:
    return Agent(path)


agent = get_agent(str(pdf_path), mode)

st.title("ledgerlens")
st.caption("Ask an annual report a question. Get a cited answer whose every number has been verified, "
           "or a clear refusal.")

examples = ["How much did net profit grow from FY2024 to FY2025?", "What was the operating margin in FY2025?",
            "Why did Cloud services revenue increase?", "What was total revenue in FY2023?",
            "Should I buy Northwind shares?"]
if pdf_path == SAMPLE:
    cols = st.columns(len(examples))
    for col, ex in zip(cols, examples, strict=False):
        if col.button(ex, use_container_width=True):
            st.session_state["q"] = ex

q = st.text_input("Question", key="q", placeholder="e.g. Why did attrition fall, and by how much?")
if not q:
    st.stop()

@st.cache_resource(show_spinner=False)
def offline_agent(path: str) -> Agent:
    return Agent(path, settings=Settings(llm="offline"))


with st.spinner("Planning, reading tables, checking figures…"):
    try:
        r = agent.ask(q)
    except Exception as exc:  # free-tier quota or a model outage: keep the demo usable
        reason = "daily free quota used up" if "429" in str(exc) or "RESOURCE_EXHAUSTED" in str(exc) else "model unavailable"
        st.info(f"Gemini is not answering right now ({reason}), so this answer comes from the offline mode. "
                "The pipeline, table reading and verification are the same.")
        r = offline_agent(str(pdf_path)).ask(q)

if r.refused:
    badge = '<span class="badge no">Refused</span>'
elif r.verified:
    badge = '<span class="badge ok">Verified</span>'
else:
    badge = '<span class="badge bad">Unverified</span>'
retries = sum(t["step"] == "answer" for t in r.trace) - 1
extra = '<span class="badge no">self-corrected</span>' if retries and not r.refused else ""
st.markdown(f"{badge}{extra}<span style='opacity:.7;font-size:.85rem'>{r.llm} · {r.seconds}s · "
            f"{r.usage.get('calls', 0)} LLM calls</span>", unsafe_allow_html=True)
st.markdown(f"<div class='answer'>{r.answer}</div>", unsafe_allow_html=True)

t1, t2, t3, t4, t5 = st.tabs(["Table evidence", "Calculations", "Passages", "Agent trace", "Evaluation"])
with t1:
    found = [x for x in r.records if x.get("status") == "found"]
    if found:
        st.dataframe([{k: x.get(k) for k in ("attribute", "matched_label", "column", "value", "page", "confidence", "check")}
                      for x in found], use_container_width=True, hide_index=True)
    missing = sorted({x["attribute"] for x in r.records if x.get("status") != "found"})
    if missing:
        st.caption("Not found in any table: " + ", ".join(missing))
    if not r.records:
        st.caption("No table lookups were needed.")
with t2:
    if r.computations:
        for c in r.computations:
            ins = " vs ".join(f"{i['value']:,} ({i['column']})" for i in c.get("inputs", []))
            st.markdown(f"**{c['label']}** = `{c['display']}`  \n<small>{c['op']} of {ins} · pages {c['pages']}</small>",
                        unsafe_allow_html=True)
    else:
        st.caption("No arithmetic was needed.")
with t3:
    for ch in r.chunks:
        st.markdown(f"**{ch.id} · page {ch.page}**")
        st.write(ch.text)
    if not r.chunks:
        st.caption("No narrative passages were needed.")
with t4:
    for t in r.trace:
        detail = {k: v for k, v in t.items() if k not in ("step", "ms") and v not in ([], None, "")}
        st.markdown(f"<div class='step'><b>{t['step']}</b> · {t['ms']} ms · "
                    f"<span style='opacity:.75'>{json.dumps(detail, default=str)[:400]}</span></div>",
                    unsafe_allow_html=True)
with t5:
    files = sorted(RESULTS.glob("*.md"), key=lambda p: (p.stem != "gemini", p.stem))
    if files:
        for f in files:
            with st.expander(f.stem, expanded=f is files[0]):
                st.markdown(f.read_text())
    else:
        st.caption("Run `ledgerlens eval` to generate results.")
