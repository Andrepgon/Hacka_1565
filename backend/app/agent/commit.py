"""What `confirm` executes. The only place where the agent writes outside the chat.

Each proposal has a `kind`; add a handler per kind. The default one saves a
record in the store and returns a protocol id (swap it for a real API call).
"""

from typing import Awaitable, Callable

from app.store import ChatStore

CommitHandler = Callable[[dict, str, ChatStore], Awaitable[str]]


async def save_request(proposal: dict, chat_id: str, store: ChatStore) -> str:
    return await store.add_record(chat_id, proposal["kind"], {
        "summary": proposal["summary"],
        "details": proposal.get("details", ""),
    })


COMMIT_HANDLERS: dict[str, CommitHandler] = {
    "request": save_request,
}


async def commit_proposal(proposal: dict, chat_id: str, store: ChatStore) -> str:
    handler = COMMIT_HANDLERS.get(proposal["kind"], save_request)
    return await handler(proposal, chat_id, store)
