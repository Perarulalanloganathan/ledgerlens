"""Runtime settings, read from environment variables so the same code runs locally, in CI and on a host."""
from __future__ import annotations

import os
from dataclasses import dataclass, field


def _env(name: str, default: str) -> str:
    value = os.environ.get(name, "").strip()
    return value or default


@dataclass(frozen=True)
class Settings:
    #: "gemini", "offline", or "auto" (gemini when GEMINI_API_KEY is set, otherwise offline)
    llm: str = field(default_factory=lambda: _env("LEDGERLENS_LLM", "auto"))
    #: Generation model. Override if Google renames or retires it.
    model: str = field(default_factory=lambda: _env("LEDGERLENS_MODEL", "gemini-3.6-flash"))
    #: Model for the planning step. Defaults to ``model``; a separate model spreads free-tier quota.
    plan_model: str = field(default_factory=lambda: _env("LEDGERLENS_PLAN_MODEL", ""))
    #: Embedding model used for dense retrieval when the Gemini backend is active.
    embed_model: str = field(default_factory=lambda: _env("LEDGERLENS_EMBED_MODEL", "gemini-embedding-001"))
    #: How the agent reaches tabledig: "direct" (Python call) or "mcp" (stdio MCP server).
    table_backend: str = field(default_factory=lambda: _env("LEDGERLENS_TABLE_BACKEND", "direct"))
    #: Chunks of narrative text handed to the answer step.
    top_k: int = field(default_factory=lambda: int(_env("LEDGERLENS_TOP_K", "4")))
    #: Answer attempts before the agent gives up and refuses.
    max_attempts: int = field(default_factory=lambda: int(_env("LEDGERLENS_MAX_ATTEMPTS", "2")))
    #: Minimum seconds between Gemini calls. The free tier allows only a few requests per minute.
    min_interval: float = field(default_factory=lambda: float(_env("LEDGERLENS_MIN_INTERVAL", "0")))
    #: Timeout for a single Gemini request, in seconds.
    request_timeout: float = field(default_factory=lambda: float(_env("LEDGERLENS_TIMEOUT", "60")))

    @property
    def api_key(self) -> str:
        return os.environ.get("GEMINI_API_KEY", "") or os.environ.get("GOOGLE_API_KEY", "")

    @property
    def resolved_llm(self) -> str:
        if self.llm == "auto":
            return "gemini" if self.api_key else "offline"
        return self.llm
