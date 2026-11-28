"""Agentic tool loop.

Each round the answer model may call tools. Tool results go back as
ToolMessages with numbered evidence [n]. The loop stops when the model answers
in text, or after `agent_max_rounds`: the round before the last gets a limit
note, and the last round runs with tool_choice="none" so the turn always ends
with text. Then the citation check drops sentences with invalid [n].
"""

import logging
from dataclasses import dataclass, field
from datetime import date
from typing import Callable

from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage

from app.agent.prompts import render
from app.agent.state import TurnDeps
from app.events import ev
from app.guardrails import FENCE_RULE, check_citations, fence
from app.llm import call_model, to_messages
from app.tools.base import Citation, ToolContext, ToolResult
from app.tools.registry import openai_tools, run_tool

log = logging.getLogger(__name__)

LIMIT_NOTE = ("Limite de chamadas de ferramenta atingido. Responda agora com o que já tem "
              "e diga claramente o que faltou.")
EMPTY_ANSWER = "Não consegui concluir a pesquisa desta vez. Pode reformular a pergunta?"
SNIPPET_FOR_MODEL = 1_500
SNIPPET_FOR_UI = 300


@dataclass
class SourceBook:
    """Numbers every citation of the turn: [1], [2], ... across all tools."""

    items: dict[int, Citation] = field(default_factory=dict)

    def add(self, citations: list[Citation]) -> list[int]:
        numbers = []
        for c in citations:
            n = len(self.items) + 1
            self.items[n] = c
            numbers.append(n)
        return numbers


@dataclass
class LoopResult:
    text: str
    sources: list[dict]  # `source` event fields, renumbered
    rounds: int


def tool_message(result: ToolResult, numbers: list[int], book: SourceBook) -> str:
    parts = [f"status: {result.status}", result.for_model]
    if numbers:
        lines = []
        for n in numbers:
            c = book.items[n]
            url = f" ({c.url})" if c.url else ""
            lines.append(f"[{n}] {c.title}{url}: {c.snippet[:SNIPPET_FOR_MODEL]}")
        parts.append("Fontes (cite com o número entre colchetes):\n" + fence("\n".join(lines)))
    return "\n\n".join(parts)


async def run_agent_loop(
    *, chat_id: str, question: str, history: list[dict], summary: str, hint: str, deps: TurnDeps,
    emit: Callable[[dict], None], tool_names: list[str] | None = None,
) -> LoopResult:
    settings = deps.settings
    tools = openai_tools(tool_names) or None
    ctx = ToolContext(chat_id=chat_id, settings=settings, http=deps.http, ledger=deps.ledger)
    book = SourceBook()
    system = render("agent", scope=settings.app_scope or "assistente geral", hint=fence(hint or question),
                    summary=fence(summary) if summary else "(vazio)", fence_rule=FENCE_RULE,
                    today=date.today().isoformat())
    messages = [SystemMessage(system), *to_messages(history), HumanMessage(question)]

    max_rounds = settings.agent_max_rounds
    text, rounds = "", 0
    for round_no in range(max_rounds):
        rounds = round_no + 1
        last = round_no == max_rounds - 1
        result = await call_model("answer", messages, tools=tools, tool_choice="none" if last else None,
                                  ledger=deps.ledger)
        if not result.tool_calls or last:
            if result.tool_calls:
                log.warning("tool call on the final round ignored: %s", [c["name"] for c in result.tool_calls])
            text = result.text
            break

        messages.append(result.message)
        for call in result.tool_calls:
            step_id = f"tool:{call['id']}"
            emit(ev("step", id=step_id, label=f"Ferramenta: {call['name']}", status="running"))
            res = await run_tool(call["name"], call["args"], ctx)
            numbers = book.add(res.citations)
            if res.display:
                emit(ev("tool.display", tool=call["name"], display=res.display))
            emit(ev("step", id=step_id, label=f"Ferramenta: {call['name']}",
                    status="error" if res.status == "error" else "done"))
            messages.append(ToolMessage(content=tool_message(res, numbers, book), tool_call_id=call["id"]))
        if round_no + 1 == max_rounds - 1:
            messages.append(HumanMessage(LIMIT_NOTE))

    checked = check_citations(text, set(book.items))
    sources = []
    for new_n, old_n in enumerate(checked.used, start=1):
        c = book.items[old_n]
        sources.append({"n": new_n, "title": c.title, "snippet": c.snippet[:SNIPPET_FOR_UI],
                        "url": c.url, "kind": c.kind})
    return LoopResult(text=checked.text or EMPTY_ANSWER, sources=sources, rounds=rounds)
