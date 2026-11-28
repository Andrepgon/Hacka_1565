"""Chat routes: POST /api/chat (SSE) and GET /api/chats/{chat_id}."""

import uuid
from typing import Literal, get_args

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, model_validator

from app.agent.actions import BUTTON_ACTIONS
from app.agent.turn import run_turn
from app.events import Emitter
from app.services import Services
from app.sse import sse_response

router = APIRouter()

# Only button actions can be forced by a client (see actions.BUTTON_ACTIONS).
# Anything else (clarify, propose, ...) needs router arguments and gets 422.
ButtonAction = Literal["confirm", "cancel"]
assert set(get_args(ButtonAction)) == BUTTON_ACTIONS, "keep ButtonAction in sync with BUTTON_ACTIONS"


class ChatRequest(BaseModel):
    chat_id: str | None = Field(default=None, max_length=100)
    message: str = Field(default="", max_length=8_000)
    client_message_id: str | None = Field(default=None, max_length=100)
    action: ButtonAction | None = None  # forced by a UI button; skips the LLM router

    @model_validator(mode="after")
    def message_or_action(self) -> "ChatRequest":
        if not self.message.strip() and self.action is None:
            raise ValueError("send a message or an action")
        return self


def _services(request: Request) -> Services:
    return request.app.state.services


@router.post("/chat")
async def chat(body: ChatRequest, request: Request):
    emitter = Emitter(turn_id=uuid.uuid4().hex[:12])
    source = run_turn(
        _services(request), emitter, chat_id=body.chat_id, message=body.message.strip(),
        client_message_id=body.client_message_id, action=body.action,
    )
    return sse_response(source, emitter)


@router.get("/chats/{chat_id}")
async def get_chat(chat_id: str, request: Request):
    store = _services(request).store
    if await store.get_chat(chat_id) is None:
        raise HTTPException(status_code=404, detail="chat not found")
    messages = []
    for m in await store.list_messages(chat_id):
        item = {"role": m["role"], "content": m["content"]}
        if m["sources"]:
            item["sources"] = m["sources"]
        messages.append(item)
    return {"chat_id": chat_id, "messages": messages}
