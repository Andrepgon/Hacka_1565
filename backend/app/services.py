"""App-wide services, built once by create_app() and kept on app.state."""

import asyncio
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

import httpx

from app.llm import LLM
from app.settings import Settings
from app.store import ChatStore


@dataclass
class Services:
    settings: Settings
    llm: LLM
    store: ChatStore
    http: httpx.AsyncClient
    graph: Any  # compiled LangGraph
    # One lock per chat: a second message while a turn runs gets "chat_busy".
    # In-process only (one replica). Grows with chats; fine for a hackathon.
    # Set when the configured store failed at boot and the app fell back to memory.
    store_fallback: str = ""
    locks: dict[str, asyncio.Lock] = field(default_factory=lambda: defaultdict(asyncio.Lock))
