"""Turn graph (LangGraph StateGraph):

    START -> scope -> understand -> answer | agent | clarify | propose | confirm | cancel -> END
                 \\-> END (refused)

- Nodes emit SSE events through LangGraph's stream writer (stream_mode="custom").
- Dependencies arrive as runtime context (TurnDeps), never checkpointed.
- The checkpointer (in-memory, thread_id = chat_id) keeps the last turn's state
  for debugging (`graph.get_state(config)`) and future interrupts. Durable
  data (messages, pending proposal) lives in the store.
"""

import logging
import uuid
from datetime import UTC, date, datetime, timedelta

from langgraph.checkpoint.memory import InMemorySaver  # a.k.a. MemorySaver
from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime

from app.agent.actions import ACTIONS, BUTTON_ACTIONS, allowed_actions
from app.agent.commit import commit_proposal
from app.agent.loop import run_agent_loop
from app.agent.prompts import render
from app.agent.router import (
    DEFAULT_QUESTION,
    MAX_OPTIONS,
    PROPOSE_QUESTION,
    Decision,
    decide,
    validate_decision,
)
from app.agent.state import TurnDeps, TurnState
from app.events import ev
from app.guardrails import FENCE_RULE, check_scope, fence
from app.llm import call_model

log = logging.getLogger(__name__)

PROPOSAL_TTL = timedelta(minutes=10)
TEXT_CHUNK = 32  # buffered text is sent in pieces of ~32 chars, cut after spaces

REFUSAL_OUT_OF_SCOPE = "Isso foge do que eu consigo ajudar aqui. Posso ajudar com: {scope}."
REFUSAL_UNVERIFIED = "Não consegui verificar o assunto da mensagem agora. Tente de novo em instantes."


def emit_text(writer, text: str) -> None:
    """Send already-final text as text.delta pieces without splitting words or [n]."""
    words = text.split(" ")
    piece = ""
    for i, word in enumerate(words):
        last = i == len(words) - 1
        piece += word if last else word + " "
        if piece and (len(piece) >= TEXT_CHUNK or last):
            writer(ev("text.delta", text=piece))
            piece = ""


def read_decision(state: TurnState) -> Decision:
    """The router decision stored in the state, as a model again."""
    return Decision.model_validate(state["decision"])


# ---------------------------------------------------------------------------
# Nodes
# ---------------------------------------------------------------------------


async def scope_node(state: TurnState, runtime: Runtime[TurnDeps]) -> dict:
    deps = runtime.context
    scope = deps.settings.app_scope
    message = state.get("message", "")
    # Skip the classifier: no scope set, button press, answer to a proposal, very short message.
    if (not scope or state.get("forced_action") in BUTTON_ACTIONS or state.get("pending")
            or len(message.split()) <= 3):
        return {"refused": False}

    writer = get_stream_writer()
    writer(ev("step", id="scope", label="Conferindo o assunto", status="running"))
    verdict = await check_scope(message, scope, deps.ledger)
    writer(ev("step", id="scope", label="Conferindo o assunto", status="done"))
    if verdict is True:
        return {"refused": False}

    reason = "out_of_scope" if verdict is False else "scope_unverified"
    text = REFUSAL_OUT_OF_SCOPE.format(scope=scope) if verdict is False else REFUSAL_UNVERIFIED
    writer(ev("refusal", reason=reason, message=text))
    return {"refused": True, "answer": text}


async def understand(state: TurnState, runtime: Runtime[TurnDeps]) -> dict:
    forced = state.get("forced_action")
    if forced:  # a UI button chose the action: no LLM, no injection
        # The API only lets BUTTON_ACTIONS through; their nodes handle "nothing pending".
        # Anything else forced (direct run_turn call) is checked like a router decision:
        # outside allowed_actions -> clarify; propose without summary -> clarify.
        allowed = allowed_actions(has_pending=state.get("pending") is not None)
        if forced not in BUTTON_ACTIONS and forced not in allowed:
            log.warning("forced action %r not allowed here; asking instead", forced)
        decision = validate_decision(Decision(reason="ação escolhida pelo cliente", action=forced),
                                     [*allowed, *BUTTON_ACTIONS])
        return {"decision": decision.model_dump()}

    writer = get_stream_writer()
    writer(ev("step", id="route", label="Entendendo o pedido", status="running"))
    decision = await decide(state["message"], state.get("history", []), state.get("pending"), runtime.context)
    writer(ev("step", id="route", label="Entendendo o pedido", status="done"))
    return {"decision": decision.model_dump()}


async def answer(state: TurnState, runtime: Runtime[TurnDeps]) -> dict:
    deps = runtime.context
    writer = get_stream_writer()
    writer(ev("step", id="answer", label="Escrevendo a resposta", status="running"))
    summary = state.get("summary")
    system = render("answer", scope=deps.settings.app_scope or "assistente geral",
                    summary=fence(summary) if summary else "(vazio)", fence_rule=FENCE_RULE,
                    today=date.today().isoformat())
    messages = [{"role": "system", "content": system}, *state.get("history", []),
                {"role": "user", "content": state["message"]}]
    result = await call_model("answer", messages, ledger=deps.ledger,
                              on_delta=lambda t: writer(ev("text.delta", text=t)))
    writer(ev("step", id="answer", label="Escrevendo a resposta", status="done"))
    return {"answer": result.text, "sources": []}


async def agent(state: TurnState, runtime: Runtime[TurnDeps]) -> dict:
    deps = runtime.context
    writer = get_stream_writer()
    result = await run_agent_loop(
        chat_id=state["chat_id"], question=state["message"], history=state.get("history", []),
        summary=state.get("summary", ""), hint=read_decision(state).query or "", deps=deps, emit=writer,
    )
    writer(ev("step", id="answer", label="Escrevendo a resposta", status="running"))
    for source in result.sources:
        writer(ev("source", **source))
    emit_text(writer, result.text)
    writer(ev("step", id="answer", label="Escrevendo a resposta", status="done"))
    return {"answer": result.text, "sources": result.sources}


def ask(text: str | None, options: list[str] | None = None) -> dict:
    """Emit a `question` event; never with an empty text (defense in depth)."""
    text = (text or "").strip() or DEFAULT_QUESTION
    options = [o for o in (options or []) if o and o.strip()][:MAX_OPTIONS] or None
    get_stream_writer()(ev("question", id=uuid.uuid4().hex[:12], text=text, options=options))
    return {"answer": text}


async def clarify(state: TurnState, runtime: Runtime[TurnDeps]) -> dict:
    d = read_decision(state)
    return ask(d.question, d.options)


async def propose(state: TurnState, runtime: Runtime[TurnDeps]) -> dict:
    deps = runtime.context
    d = read_decision(state)
    if not (d.summary or "").strip():  # nothing to confirm: ask, never save a broken pending
        return ask(PROPOSE_QUESTION)
    proposal = {
        "id": uuid.uuid4().hex[:12],
        "kind": "request",
        "summary": d.summary,
        "details": state["message"],
        "expires_at": (datetime.now(UTC) + PROPOSAL_TTL).isoformat(),
    }
    await deps.store.update_chat(state["chat_id"], pending=proposal)
    get_stream_writer()(ev("proposal", id=proposal["id"], summary=proposal["summary"],
                           expires_at=proposal["expires_at"]))
    return {"answer": f"Proposta aguardando confirmação: {proposal['summary']}"}


async def confirm(state: TurnState, runtime: Runtime[TurnDeps]) -> dict:
    deps = runtime.context
    writer = get_stream_writer()
    pending = state.get("pending")
    if not pending:
        text = "Não há nada pendente para confirmar."
    elif datetime.fromisoformat(pending["expires_at"]) <= datetime.now(UTC):
        await deps.store.update_chat(state["chat_id"], pending=None)
        text = "A proposta expirou. Peça de novo e eu preparo outra."
    else:
        writer(ev("step", id="commit", label="Executando", status="running"))
        record_id = await commit_proposal(pending, state["chat_id"], deps.store)
        await deps.store.update_chat(state["chat_id"], pending=None)
        writer(ev("step", id="commit", label="Executando", status="done"))
        text = f"Feito: {pending['summary']}. Protocolo {record_id[:8]}."
    emit_text(writer, text)
    return {"answer": text}


async def cancel(state: TurnState, runtime: Runtime[TurnDeps]) -> dict:
    deps = runtime.context
    text = "Ok, cancelei." if state.get("pending") else "Não há nada pendente para cancelar."
    await deps.store.update_chat(state["chat_id"], pending=None)
    emit_text(get_stream_writer(), text)
    return {"answer": text}


# ---------------------------------------------------------------------------
# Graph
# ---------------------------------------------------------------------------

ACTION_NODES = {"answer": answer, "agent": agent, "clarify": clarify,
                "propose": propose, "confirm": confirm, "cancel": cancel}
assert set(ACTION_NODES) == set(ACTIONS), "every action needs a node with the same name"


def after_scope(state: TurnState) -> str:
    return END if state.get("refused") else "understand"


def route(state: TurnState) -> str:
    action = state["decision"]["action"]
    return action if action in ACTION_NODES else "clarify"


def build_graph():
    g = StateGraph(TurnState, context_schema=TurnDeps)
    g.add_node("scope", scope_node)
    g.add_node("understand", understand)
    for name, fn in ACTION_NODES.items():
        g.add_node(name, fn)
        g.add_edge(name, END)
    g.add_edge(START, "scope")
    g.add_conditional_edges("scope", after_scope, ["understand", END])
    g.add_conditional_edges("understand", route, list(ACTION_NODES))
    return g.compile(checkpointer=InMemorySaver())
