"""Tool contract (CONTRATO.md).

A tool returns two channels:
- `for_model`: text the LLM reads (rules + data). Citations are appended by
  the agent loop as numbered evidence [n].
- `display`: what the UI shows (becomes a `tool.display` event): `cards`,
  map `points`, `table`...
"""

from dataclasses import dataclass, field
from typing import Literal

import httpx
from pydantic import BaseModel

from app.cost import CostLedger
from app.settings import Settings


class Citation(BaseModel):
    title: str
    snippet: str
    url: str | None = None
    kind: Literal["doc", "web", "tool"] = "doc"


class ToolResult(BaseModel):
    for_model: str
    display: dict | None = None
    citations: list[Citation] = []
    status: Literal["ok", "empty", "error"] = "ok"

    @classmethod
    def error(cls, message: str) -> "ToolResult":
        return cls(for_model=f"ERRO: {message}", status="error")


@dataclass
class ToolContext:
    """What a tool may use. Built once per turn by the agent loop."""

    chat_id: str
    settings: Settings
    http: httpx.AsyncClient
    ledger: CostLedger | None = None
    extras: dict = field(default_factory=dict)  # put your own dependencies here
