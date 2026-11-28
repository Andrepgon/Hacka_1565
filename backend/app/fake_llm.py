"""Fake chat model: scripted in tests, heuristic in demo mode (LLM_FAKE=1).

It is a real LangChain `BaseChatModel`, so it goes through the same code path
as ChatOpenAI inside `app.llm.call_model` (bind_tools, response_format,
the model cascade, streaming, usage metadata).

Script items (pushed per role with `FakeScript.push(role, *items)`):
- "text"                         -> plain text answer
- {"tool_calls": [{"name", "args"}], "text"?: str} -> tool call message
- {...any other dict...}         -> JSON text (structured output)
- an Exception instance          -> raised (tests cascades and error events)
- an AIMessage                   -> returned as is
- callable(messages, kwargs)     -> computes one of the above
When a role's queue is empty, the demo heuristic answers.
"""

import json
import re
import uuid
from collections import defaultdict, deque
from dataclasses import dataclass, field
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import (
    AIMessage,
    AIMessageChunk,
    BaseMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)
from langchain_core.outputs import ChatGeneration, ChatGenerationChunk, ChatResult
from pydantic import ConfigDict


@dataclass
class FakeCall:
    role: str
    model: str
    messages: list[BaseMessage]
    kwargs: dict


@dataclass
class FakeScript:
    queues: dict[str, deque] = field(default_factory=lambda: defaultdict(deque))
    calls: list[FakeCall] = field(default_factory=list)

    def push(self, role: str, *items: Any) -> "FakeScript":
        self.queues[role].extend(items)
        return self

    def pop(self, role: str) -> Any:
        q = self.queues[role]
        return q.popleft() if q else None

    def calls_for(self, role: str) -> list[FakeCall]:
        return [c for c in self.calls if c.role == role]


class FakeChatModel(BaseChatModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    model_name: str = "fake"
    role: str = "answer"
    script: FakeScript | None = None

    @property
    def _llm_type(self) -> str:
        return "fake-chat"

    def bind_tools(self, tools, *, tool_choice=None, **kwargs):
        return self.bind(tools=list(tools), tool_choice=tool_choice, **kwargs)

    # --- LangChain hooks ---
    def _generate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:
        return ChatResult(generations=[ChatGeneration(message=self._reply(messages, kwargs))])

    async def _agenerate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:
        reply = self._reply(messages, kwargs)
        return ChatResult(generations=[ChatGeneration(message=reply)])

    async def _astream(self, messages, stop=None, run_manager=None, **kwargs):
        msg = self._reply(messages, kwargs)
        meta = {"model_name": self.model_name}
        if msg.tool_calls:
            chunks = [
                {"name": tc["name"], "args": json.dumps(tc["args"]), "id": tc["id"], "index": i}
                for i, tc in enumerate(msg.tool_calls)
            ]
            yield ChatGenerationChunk(message=AIMessageChunk(content="", tool_call_chunks=chunks))
        if isinstance(msg.content, str):
            # Leading spaces stay attached to the following word: "a b" -> "a", " b".
            for piece in re.findall(r"\s*\S+|\s+$", msg.content):
                yield ChatGenerationChunk(message=AIMessageChunk(content=piece))
        elif msg.content:
            yield ChatGenerationChunk(message=AIMessageChunk(content=msg.content))
        yield ChatGenerationChunk(
            message=AIMessageChunk(content="", usage_metadata=msg.usage_metadata, response_metadata=meta)
        )

    # --- core ---
    def _reply(self, messages: list[BaseMessage], kwargs: dict) -> AIMessage:
        script = self.script
        if script is not None:
            script.calls.append(FakeCall(self.role, self.model_name, list(messages), dict(kwargs)))
        item = script.pop(self.role) if script is not None else None
        if callable(item) and not isinstance(item, BaseException):
            item = item(messages, kwargs)
        if item is None:
            item = demo_reply(messages, kwargs)
        msg = _to_message(item)
        tokens_in = sum(_words(m) for m in messages)
        tokens_out = max(1, _words(msg))
        msg.usage_metadata = {
            "input_tokens": tokens_in,
            "output_tokens": tokens_out,
            "total_tokens": tokens_in + tokens_out,
        }
        msg.response_metadata = {**msg.response_metadata, "model_name": self.model_name}
        return msg


def _to_message(item: Any) -> AIMessage:
    if isinstance(item, BaseException):
        raise item
    if isinstance(item, AIMessage):
        return item.model_copy()
    if isinstance(item, str):
        return AIMessage(content=item)
    if isinstance(item, dict) and "tool_calls" in item:
        calls = [
            {"name": c["name"], "args": c.get("args", {}), "id": c.get("id") or f"call_{uuid.uuid4().hex[:8]}",
             "type": "tool_call"}
            for c in item["tool_calls"]
        ]
        return AIMessage(content=item.get("text", ""), tool_calls=calls)
    if isinstance(item, dict):
        return AIMessage(content=json.dumps(item, ensure_ascii=False))
    raise TypeError(f"unsupported fake script item: {item!r}")


def _words(m: BaseMessage) -> int:
    c = m.content
    text = c if isinstance(c, str) else json.dumps(c, ensure_ascii=False)
    return len(text.split())


def _text(m: BaseMessage) -> str:
    c = m.content
    if isinstance(c, str):
        return c
    return " ".join(b.get("text", "") if isinstance(b, dict) else str(b) for b in c)


# ---------------------------------------------------------------------------
# Demo heuristic: plausible answers without any API key.
# ---------------------------------------------------------------------------

FENCE_TAGS = re.compile(r"</?dados>")


def demo_reply(messages: list[BaseMessage], kwargs: dict) -> Any:
    system = " ".join(_text(m) for m in messages if isinstance(m, SystemMessage))
    humans = [m for m in messages if isinstance(m, HumanMessage)]
    user = FENCE_TAGS.sub("", _text(humans[-1])).strip() if humans else ""

    schema = (kwargs.get("response_format") or {}).get("json_schema", {}).get("name")
    if schema == "Decision":
        return demo_decision(user, system)
    if schema == "ScopeVerdict":
        return {"reason": "modo demonstração", "in_scope": True}
    if schema:
        return {}

    tools = kwargs.get("tools") or []
    if any(t.get("type") == "web_search" for t in tools):
        return AIMessage(content=[{
            "type": "text",
            "text": f"Resultado de demonstração para: {user[:120]}",
            "annotations": [{"type": "url_citation", "url": "https://example.org/demo",
                             "title": "Página de demonstração"}],
        }])

    names = [t["function"]["name"] for t in tools if t.get("type") == "function"]
    last_human = max((i for i, m in enumerate(messages) if isinstance(m, HumanMessage)), default=-1)
    used_tools = any(isinstance(m, ToolMessage) for m in messages[last_human + 1:])
    if names and kwargs.get("tool_choice") != "none" and not used_tools:
        return {"tool_calls": [_demo_tool_call(user, names)]}
    return demo_answer(user, messages)


def demo_decision(user: str, system: str) -> dict:
    low = user.lower()
    has_pending = "- confirm:" in system
    decision = {"reason": "heurística do modo demonstração", "action": "agent", "question": None,
                "options": None, "summary": None, "query": user,
                "suggestions": ["Que horas são agora?", "Onde fica o Centro no mapa?"]}
    if has_pending and re.search(r"\b(sim|confirmo|pode|ok|isso)\b", low):
        decision.update(action="confirm", query=None)
    elif has_pending and re.search(r"\b(n[aã]o|cancela|desisto)\b", low):
        decision.update(action="cancel", query=None)
    elif re.match(r"^(oi|ol[aá]|bom dia|boa tarde|boa noite|obrigad)", low):
        decision.update(action="answer", query=None)
    elif re.search(r"\b(registrar|abrir|solicitar|reclamar|agendar|enviar)\b", low):
        decision.update(action="propose", summary=f"Registrar pedido: {user[:120]}", query=None)
    elif len(low.split()) <= 1:
        decision.update(action="clarify", query=None, question="Pode dar mais detalhes do que você precisa?",
                        options=["Buscar nos documentos", "Ver no mapa"])
    return decision


def _demo_tool_call(user: str, names: list[str]) -> dict:
    low = user.lower()
    if "now" in names and re.search(r"\b(hora|horas|data|hoje|agora)\b", low):
        return {"name": "now", "args": {}}
    if "geocode" in names and re.search(r"\b(onde|endere[cç]o|rua|mapa|bairro|fica)\b", low):
        return {"name": "geocode", "args": {"address": user[:200]}}
    if "search_docs" in names:
        return {"name": "search_docs", "args": {"query": user[:200]}}
    return {"name": names[0], "args": {}}


def demo_answer(user: str, messages: list[BaseMessage]) -> str:
    evidence = [_text(m) for m in messages if isinstance(m, ToolMessage)]
    for text in evidence:
        m = re.search(r"\[(\d+)\]\s*([^\n:]{1,120})", text)
        if m:
            return (f"Modo demonstração (LLM_FAKE=1). Encontrei uma fonte sobre isso: "
                    f"{m.group(2).strip()} [{m.group(1)}]. Configure OPENAI_API_KEY para respostas reais.")
    if evidence:
        body = evidence[-1]
        if body.startswith("status: empty"):
            return ("Modo demonstração (LLM_FAKE=1): não encontrei nada sobre isso. "
                    "Carregue documentos e configure OPENAI_API_KEY para respostas reais.")
        lines = [ln for ln in body.splitlines() if ln.strip() and not ln.startswith("status:")]
        first = " ".join(lines[0].split())[:160] if lines else "ok"
        return f"Modo demonstração (LLM_FAKE=1). A ferramenta respondeu: {first}"
    return (f"Modo demonstração (LLM_FAKE=1): recebi \"{user[:200]}\". "
            "Configure OPENAI_API_KEY para respostas reais.")
