"""The agent's tools: tabledig for numbers in tables, and a calculator so the LLM never does arithmetic."""
from __future__ import annotations

import asyncio
import json
import re
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Metric:
    name: str
    aliases: list[str] = field(default_factory=list)
    period: str | None = None  # "latest", "previous", a column label such as "FY2024", or None for all

    def as_line(self) -> str:
        return self.name + ("=" + "|".join(self.aliases) if self.aliases else "")


class TableTool:
    """Look up named rows with tabledig, either in-process or through its MCP server."""

    def __init__(self, backend: str = "direct"):
        if backend not in ("direct", "mcp"):
            raise ValueError("table backend must be 'direct' or 'mcp'")
        self.backend = backend

    def lookup(self, pdf: str | Path, metrics: list[Metric]) -> list[dict]:
        if not metrics:
            return []
        lines = [m.as_line() for m in metrics]
        if self.backend == "mcp":
            return asyncio.run(self._lookup_mcp(str(pdf), lines))
        from tabledig.mcp_server import extract_attributes  # same contract the MCP server exposes

        return extract_attributes(str(pdf), lines)

    @staticmethod
    async def _lookup_mcp(pdf: str, lines: list[str]) -> list[dict]:
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        params = StdioServerParameters(command="tabledig-mcp", args=[])
        async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
            await session.initialize()
            result = await session.call_tool("extract_attributes", {"path": pdf, "attributes": lines})
        if getattr(result, "structuredContent", None):
            data = result.structuredContent
            return data.get("result", data) if isinstance(data, dict) else data
        records: list[dict] = []
        for part in result.content:
            text = getattr(part, "text", "")
            if text:
                parsed = json.loads(text)
                records.extend(parsed if isinstance(parsed, list) else [parsed])
        return records


_YEAR = re.compile(r"(19|20)\d{2}")


def _period_rank(column: str | None) -> int:
    years = [int(m.group(0)) for m in _YEAR.finditer(column or "")]
    return max(years) if years else -1


def values_by_period(records: list[dict], metric: str) -> dict[str, dict]:
    """Found records for one metric keyed by column label, oldest period first."""
    rows = [r for r in records if r.get("attribute") == metric and r.get("status") == "found" and r.get("value") is not None]
    rows.sort(key=lambda r: _period_rank(r.get("column")))
    return {r.get("column") or "value": r for r in rows}


def pick(records: list[dict], metric: str, period: str | None) -> dict | None:
    by = values_by_period(records, metric)
    if not by:
        return None
    cols = list(by)
    if period in (None, "", "latest"):
        return by[cols[-1]]
    if period == "previous":
        return by[cols[-2]] if len(cols) > 1 else None
    for col in cols:
        if period.lower().replace(" ", "") in col.lower().replace(" ", ""):
            return by[col]
    return None


def compute(op: str, a: float, b: float | None) -> float | None:
    """Deterministic arithmetic. ``a`` is the newer or numerator value, ``b`` the older or denominator."""
    if op == "difference" and b is not None:
        return round(a - b, 4)
    if op == "growth_pct" and b not in (None, 0):
        return round((a - b) / abs(b) * 100, 2)
    if op == "ratio_pct" and b not in (None, 0):
        return round(a / b * 100, 2)
    if op == "ratio" and b not in (None, 0):
        return round(a / b, 4)
    if op == "sum" and b is not None:
        return round(a + b, 4)
    return None
