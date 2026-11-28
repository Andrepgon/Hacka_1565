"""SSE event types (mirror of front/src/api/events.ts) and encoding.

Every event has the envelope {"type", "seq", "turn_id", ...fields}. Fields are
validated by the pydantic model of the type (extra fields are rejected), so a
typo becomes a test failure instead of a silent UI bug.

Code that produces events writes raw dicts: `ev("step", id="route", ...)`.
`Emitter.make()` validates them and adds the envelope.
"""

import json
from typing import Literal

from pydantic import BaseModel


class EventFields(BaseModel, extra="forbid"):
    """Base of every event payload: unknown fields are an error."""


class TurnStart(EventFields):
    chat_id: str


class Step(EventFields):
    id: str
    label: str
    status: Literal["running", "done", "skipped", "error"]


class TextDelta(EventFields):
    text: str


class Source(EventFields):
    n: int
    title: str
    snippet: str
    url: str | None = None
    kind: Literal["doc", "web", "tool"] = "doc"


class ToolDisplay(EventFields):
    tool: str
    display: dict


class Question(EventFields):
    id: str
    text: str
    options: list[str] | None = None


class Proposal(EventFields):
    id: str
    summary: str
    expires_at: str


class Suggestions(EventFields):
    items: list[str]


class Cost(EventFields):
    usd_micros: int
    tokens_in: int
    tokens_out: int


class Refusal(EventFields):
    reason: str
    message: str


class Error(EventFields):
    reason: str
    message: str
    ref: str


class Done(EventFields):
    pass


EVENT_MODELS: dict[str, type[EventFields]] = {
    "turn.start": TurnStart,
    "step": Step,
    "text.delta": TextDelta,
    "source": Source,
    "tool.display": ToolDisplay,
    "question": Question,
    "proposal": Proposal,
    "suggestions": Suggestions,
    "cost": Cost,
    "refusal": Refusal,
    "error": Error,
    "done": Done,
}


def ev(type_: str, **fields) -> dict:
    """Raw event (no envelope yet)."""
    return {"type": type_, **fields}


class Emitter:
    """Stamps seq and turn_id on events of one turn."""

    def __init__(self, turn_id: str):
        self.turn_id = turn_id
        self.seq = 0

    def make(self, type_: str, **fields) -> dict:
        model = EVENT_MODELS.get(type_)
        if model is None:
            raise ValueError(f"unknown event type: {type_!r}")
        body = model(**fields).model_dump(exclude_none=True)
        self.seq += 1
        return {"type": type_, "seq": self.seq, "turn_id": self.turn_id, **body}

    def wrap(self, raw: dict) -> dict:
        fields = {k: v for k, v in raw.items() if k != "type"}
        return self.make(raw["type"], **fields)


def encode(event: dict) -> str:
    """One SSE frame: `data: <json on one line>` + blank line."""
    return f"data: {json.dumps(event, ensure_ascii=False, separators=(',', ':'))}\n\n"
