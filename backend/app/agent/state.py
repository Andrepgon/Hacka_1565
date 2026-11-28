"""Turn state (what flows through the graph) and turn dependencies."""

from dataclasses import dataclass
from typing import TypedDict

import httpx

from app.cost import CostLedger
from app.settings import Settings
from app.store import ChatStore


class TurnState(TypedDict, total=False):
    chat_id: str
    message: str
    forced_action: str | None
    history: list[dict]  # [{"role", "content"}], already trimmed, without the current message
    summary: str
    pending: dict | None  # proposal waiting for confirm/cancel
    decision: dict  # router.Decision as dict
    answer: str  # what gets saved as the assistant message
    sources: list[dict]  # source events of the answer
    refused: bool


@dataclass
class TurnDeps:
    """Passed to nodes as LangGraph runtime context (not checkpointed)."""

    settings: Settings
    store: ChatStore
    ledger: CostLedger
    http: httpx.AsyncClient
