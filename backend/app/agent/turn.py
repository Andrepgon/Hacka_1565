"""One chat turn as an async generator of SSE events.

Order: turn.start, (steps, text, sources, ...), cost. The SSE relay appends
`done` (and turns unexpected exceptions into `error` + `done`).
"""

import logging
from typing import AsyncIterator

from app.agent.prompts import PROMPT_VERSION
from app.agent.router import Decision
from app.agent.state import TurnDeps
from app.cost import BudgetExceeded, CostLedger
from app.events import Emitter
from app.llm import ModelUnavailableError, ModelConfigError, call_model
from app.memory import summary_messages, trim_history
from app.services import Services
from app.store import new_id

log = logging.getLogger(__name__)

BUDGET_MESSAGE = "Esta pergunta passou do limite de custo por resposta. Tente algo mais simples ou mais específico."
LLM_DOWN_MESSAGE = "O modelo não respondeu agora. Tente de novo em instantes."
LLM_CONFIG_MESSAGE = "O modelo de IA não está configurado neste servidor. Confira o /health e o log do backend."
BUSY_MESSAGE = "Ainda estou respondendo a mensagem anterior deste chat."
# User-facing texts are fixed: provider errors (str(exc)) only go to the log, with the ref.


async def run_turn(
    services: Services, emitter: Emitter, *, chat_id: str | None, message: str,
    client_message_id: str | None = None, action: str | None = None,
) -> AsyncIterator[dict]:
    chat_id = chat_id or new_id()
    # Ids and version only: never the message content.
    log.info("turn start chat=%s turn=%s prompt=%s", chat_id, emitter.turn_id, PROMPT_VERSION)
    yield emitter.make("turn.start", chat_id=chat_id)

    lock = services.locks[chat_id]
    if lock.locked():
        yield emitter.make("error", reason="chat_busy", ref="busy", message=BUSY_MESSAGE)
        return
    async with lock:
        async for event in _run_locked(services, emitter, chat_id, message, client_message_id, action):
            yield event


async def _run_locked(services, emitter, chat_id, message, client_message_id, action):
    store, settings = services.store, services.settings
    await store.ensure_chat(chat_id)

    # Idempotency: the same client_message_id replays the saved answer, no new LLM call.
    if client_message_id:
        previous = await store.find_reply(chat_id, client_message_id)
        if previous is not None:
            for source in previous["sources"]:
                yield emitter.make("source", **source)
            yield emitter.make("text.delta", text=previous["content"])
            yield emitter.make("cost", usd_micros=0, tokens_in=0, tokens_out=0)
            return

    ledger = CostLedger(settings.turn_budget_micros)
    chat = await store.get_chat(chat_id) or {}
    stored = await store.list_messages(chat_id)
    history_all = [{"role": m["role"], "content": m["content"]} for m in stored]
    kept, dropped = trim_history(history_all + [{"role": "user", "content": message}],
                                 settings.history_max_tokens)
    history = kept[:-1]  # the current message goes separately

    if not (client_message_id and await store.has_client_message(chat_id, client_message_id)):
        await store.add_message(chat_id, "user", message or f"({action})", client_message_id=client_message_id)

    deps = TurnDeps(settings=settings, store=store, ledger=ledger, http=services.http)
    final: dict = {}
    try:
        summary = await _update_summary(store, chat_id, chat, dropped, ledger)
        state_in = {  # every key is reset: the checkpointer keeps the previous turn's values
            "chat_id": chat_id, "message": message, "forced_action": action, "history": history,
            "summary": summary, "pending": chat.get("pending"), "decision": {}, "answer": "",
            "sources": [], "refused": False,
        }
        config = {"configurable": {"thread_id": chat_id}}
        async for mode, chunk in services.graph.astream(state_in, config, context=deps,
                                                        stream_mode=["custom", "values"]):
            if mode == "custom":
                yield emitter.wrap(chunk)
            else:
                final = chunk
    except BudgetExceeded as exc:
        log.info("turn refused by budget: %s", exc)
        yield emitter.make("refusal", reason="budget", message=BUDGET_MESSAGE)
        final = {"answer": BUDGET_MESSAGE}
    except ModelUnavailableError as exc:  # llm.py already logged type, ref and stack trace
        yield emitter.make("error", reason="llm_unavailable", message=LLM_DOWN_MESSAGE, ref=exc.ref)
    except ModelConfigError as exc:
        log.error("llm not configured: %s", exc)  # our own text (missing key, bad cascade), no secrets
        yield emitter.make("error", reason="llm_not_configured", message=LLM_CONFIG_MESSAGE, ref="config")

    answer = final.get("answer") or ""
    decision = final.get("decision") or {}
    if answer:
        await store.add_message(
            chat_id, "assistant", answer, sources=final.get("sources") or [], reply_to=client_message_id,
            meta={"action": decision.get("action"), "prompt_version": PROMPT_VERSION,
                  "usd_micros": ledger.spent_micros},
        )
    if decision.get("suggestions") and not final.get("refused"):
        yield emitter.make("suggestions", items=Decision.model_validate(decision).suggestions)
    yield emitter.make("cost", **ledger.summary())


async def _update_summary(store, chat_id: str, chat: dict, dropped: list[dict], ledger: CostLedger) -> str:
    """Append-only summary of messages that no longer fit in the history."""
    summary = chat.get("summary") or ""
    done = chat.get("summarized_count") or 0
    new = dropped[done:]
    if not new:
        return summary
    result = await call_model("router", summary_messages(summary, new), ledger=ledger)
    summary = result.text.strip() or summary
    await store.update_chat(chat_id, summary=summary, summarized_count=len(dropped))
    return summary
