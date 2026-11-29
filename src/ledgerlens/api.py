"""HTTP API.

    uvicorn ledgerlens.api:app --port 8000
    curl -F question="What was net profit in FY2025?" -F file=@report.pdf localhost:8000/ask
"""
from __future__ import annotations

import hashlib
import tempfile
from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile

from . import __version__
from .agent import Agent
from .config import Settings

SAMPLE = Path(__file__).resolve().parents[2] / "eval" / "northwind_annual_report_fy2025.pdf"
_UPLOADS = Path(tempfile.gettempdir()) / "ledgerlens"
app = FastAPI(title="ledgerlens", version=__version__,
              description="Cited, verified answers to questions about annual reports.")


@lru_cache(maxsize=8)
def _agent(path: str) -> Agent:
    return Agent(path)


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "version": __version__, "llm": Settings().resolved_llm}


@app.post("/ask")
async def ask(question: str = Form(..., min_length=3, max_length=500),
              file: UploadFile | None = File(None)) -> dict:
    if file is None:
        if not SAMPLE.exists():
            raise HTTPException(400, "Upload a PDF; the sample report is not available on this server.")
        path = SAMPLE
    else:
        data = await file.read()
        if not data.startswith(b"%PDF"):
            raise HTTPException(415, "The file is not a PDF.")
        if len(data) > 25 * 1024 * 1024:
            raise HTTPException(413, "PDF is larger than 25 MB.")
        _UPLOADS.mkdir(exist_ok=True)
        path = _UPLOADS / (hashlib.sha1(data).hexdigest()[:16] + ".pdf")
        path.write_bytes(data)
    return _agent(str(path)).ask(question).as_dict()
