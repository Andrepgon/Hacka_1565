"""Modelo de chat falso: segue um roteiro nos testes e uma heurística no modo demonstração (LLM_FAKE=1).

É um `BaseChatModel` de verdade do LangChain, então passa pelo mesmo caminho que o ChatOpenAI
dentro de `app.llm.call_model` (bind_tools, response_format, cascata de modelos, streaming e
metadados de uso).

Itens do roteiro (empilhados por papel com `FakeScript.push(papel, *itens)`):
- "texto"                        -> resposta em texto simples
- {"tool_calls": [{"name", "args"}], "text"?: str} -> mensagem com chamadas de ferramenta
- {...qualquer outro dict...}    -> o dict em JSON (saída estruturada)
- uma instância de Exception     -> levantada (testa a cascata e os eventos de erro)
- uma AIMessage                  -> devolvida como está (uma cópia)
- função(messages, kwargs)       -> calcula um dos itens acima
Quando a fila do papel está vazia, a heurística de demonstração responde.

A heurística (`demo_reply` e as funções abaixo dela) atende o chat do template: o roteador
(`Decision`), a trava de escopo (`ScopeVerdict`), as ferramentas `now`, `geocode`,
`search_docs` e `web_search` e a resposta final. Com LLM_FAKE=1, o julgamento do pós-dado e o
agente de rotas não chamam o modelo (usam `regras-v1`), o teste de conexão de `api/pos_dado.py`
devolve ok=false sem chamar, e a visão do pré-dado usa o DetectorSimulado; nenhum deles passa
por esta heurística.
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
    """Uma chamada recebida pelo modelo falso, guardada para os testes conferirem.

    Attributes:
        role: Papel da chamada.
        model: Nome do modelo da cascata que recebeu a chamada.
        messages: Mensagens enviadas ao modelo.
        kwargs: Opções ligadas ao modelo (`tools`, `tool_choice`, `response_format`...).
    """

    role: str
    model: str
    messages: list[BaseMessage]
    kwargs: dict


@dataclass
class FakeScript:
    """Roteiro dos testes: uma fila de respostas por papel e o histórico das chamadas.

    Attributes:
        queues: Fila de itens por papel; cada chamada consome o primeiro item da fila do papel.
        calls: Todas as chamadas recebidas, na ordem.
    """

    queues: dict[str, deque] = field(default_factory=lambda: defaultdict(deque))
    calls: list[FakeCall] = field(default_factory=list)

    def push(self, role: str, *items: Any) -> "FakeScript":
        """Põe os itens no fim da fila do papel e devolve o próprio roteiro, para encadear."""
        self.queues[role].extend(items)
        return self

    def pop(self, role: str) -> Any:
        """Tira e devolve o primeiro item da fila do papel; None se a fila estiver vazia."""
        q = self.queues[role]
        return q.popleft() if q else None

    def calls_for(self, role: str) -> list[FakeCall]:
        """Devolve as chamadas recebidas pelo papel, na ordem."""
        return [c for c in self.calls if c.role == role]


class FakeChatModel(BaseChatModel):
    """Modelo de chat do LangChain que responde pelo roteiro ou, sem roteiro, pela heurística.

    Informa uso de tokens contando palavras (entrada: todas as mensagens; saída: a resposta,
    no mínimo 1), para o cálculo de custo funcionar como com o modelo real.

    Attributes:
        model_name: Nome do modelo da cascata que este falso representa.
        role: Papel cuja fila do roteiro ele consome.
        script: Roteiro compartilhado; None faz toda resposta vir da heurística.
    """

    model_config = ConfigDict(arbitrary_types_allowed=True)

    model_name: str = "fake"
    role: str = "answer"
    script: FakeScript | None = None

    @property
    def _llm_type(self) -> str:
        """Identificador do tipo de modelo exigido pelo LangChain: `"fake-chat"`."""
        return "fake-chat"

    def bind_tools(self, tools, *, tool_choice=None, **kwargs):
        """Liga as ferramentas como estão, sem converter, para a heurística e os testes as lerem em `kwargs`."""
        return self.bind(tools=list(tools), tool_choice=tool_choice, **kwargs)

    # --- Ganchos do LangChain ---
    def _generate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:
        """Gera a resposta de forma síncrona; `stop` e `run_manager` são ignorados."""
        return ChatResult(generations=[ChatGeneration(message=self._reply(messages, kwargs))])

    async def _agenerate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:
        """Gera a resposta de forma assíncrona (mesmo corpo de `_generate`)."""
        reply = self._reply(messages, kwargs)
        return ChatResult(generations=[ChatGeneration(message=reply)])

    async def _astream(self, messages, stop=None, run_manager=None, **kwargs):
        """Entrega a resposta em pedaços, como um streaming real.

        Yields:
            Primeiro, um pedaço com as chamadas de ferramenta, se houver. Depois, o texto palavra
            por palavra (conteúdo em blocos sai num pedaço só). Por fim, um pedaço vazio com o
            uso de tokens e o nome do modelo.
        """
        msg = self._reply(messages, kwargs)
        meta = {"model_name": self.model_name}
        if msg.tool_calls:
            chunks = [
                {"name": tc["name"], "args": json.dumps(tc["args"]), "id": tc["id"], "index": i}
                for i, tc in enumerate(msg.tool_calls)
            ]
            yield ChatGenerationChunk(message=AIMessageChunk(content="", tool_call_chunks=chunks))
        if isinstance(msg.content, str):
            # O espaço da frente fica grudado na palavra seguinte: "a b" -> "a", " b".
            for piece in re.findall(r"\s*\S+|\s+$", msg.content):
                yield ChatGenerationChunk(message=AIMessageChunk(content=piece))
        elif msg.content:
            yield ChatGenerationChunk(message=AIMessageChunk(content=msg.content))
        yield ChatGenerationChunk(
            message=AIMessageChunk(content="", usage_metadata=msg.usage_metadata, response_metadata=meta)
        )

    # --- Núcleo ---
    def _reply(self, messages: list[BaseMessage], kwargs: dict) -> AIMessage:
        """Registra a chamada no roteiro e devolve a resposta, com uso de tokens e nome do modelo.

        A resposta é o próximo item da fila do papel (uma função na fila é chamada com
        `messages` e `kwargs`). Fila vazia, ou item que dá None, cai na heurística de
        demonstração.

        Args:
            messages: Mensagens recebidas.
            kwargs: Opções ligadas ao modelo (`tools`, `tool_choice`, `response_format`...).

        Returns:
            A AIMessage da resposta.

        Raises:
            Exception: O item do roteiro era uma exceção.
            TypeError: O item do roteiro tem um tipo que `_to_message` não aceita.
        """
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
    """Converte um item do roteiro (ou da heurística) em AIMessage, conforme a lista do topo do módulo.

    Chamada de ferramenta sem `id` ganha um `call_<8 hex>` aleatório.

    Raises:
        BaseException: O item era uma exceção; ela é levantada como está.
        TypeError: O item não é de nenhum tipo aceito.
    """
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
    """Conta as palavras da mensagem (conteúdo em blocos é contado no seu JSON); é o falso uso de tokens."""
    c = m.content
    text = c if isinstance(c, str) else json.dumps(c, ensure_ascii=False)
    return len(text.split())


def _text(m: BaseMessage) -> str:
    """Devolve o texto da mensagem; em blocos, junta com espaço o `text` de cada dicionário e os demais blocos como texto."""
    c = m.content
    if isinstance(c, str):
        return c
    return " ".join(b.get("text", "") if isinstance(b, dict) else str(b) for b in c)


# ---------------------------------------------------------------------------
# Heurística de demonstração: respostas plausíveis sem nenhuma chave de API.
# ---------------------------------------------------------------------------

FENCE_TAGS = re.compile(r"</?dados>")


def demo_reply(messages: list[BaseMessage], kwargs: dict) -> Any:
    """Escolhe a resposta de demonstração pelo que a chamada pede e devolve um item de roteiro.

    Ordem: schema `Decision` (roteador do chat) usa `demo_decision`; schema `ScopeVerdict`
    (trava de escopo) aprova a mensagem; outro schema recebe `{}`; com a ferramenta
    `web_search`, devolve um resultado com uma citação de exemplo; com ferramentas de função e
    sem resultado de ferramenta desde a última mensagem do usuário (e `tool_choice` diferente
    de `"none"`), pede uma ferramenta; senão, responde com `demo_answer`. A última mensagem do
    usuário é lida sem as marcas `<dados>`.

    Args:
        messages: Mensagens recebidas.
        kwargs: Opções ligadas ao modelo (`tools`, `tool_choice`, `response_format`).

    Returns:
        Um item que `_to_message` aceita: dict, texto ou AIMessage.
    """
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
    """Devolve uma decisão do roteador do chat do template, escolhida por palavras da mensagem.

    A ação padrão é `agent`. Com proposta pendente (`- confirm:` no prompt de sistema), "sim",
    "ok" e parecidas dão `confirm` e "não", "cancela" e parecidas dão `cancel`. Saudação dá
    `answer`; verbos como "registrar" ou "abrir" dão `propose`; mensagem de uma palavra só
    dá `clarify`.

    Args:
        user: Última mensagem do usuário.
        system: Texto de todas as mensagens de sistema, juntas.

    Returns:
        Dicionário com os campos do schema `Decision`.
    """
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
    """Escolhe uma ferramenta do chat do template pelas palavras da mensagem e devolve `{"name", "args"}`.

    Pergunta de hora ou data vai para `now`; de lugar ou endereço, para `geocode`; senão,
    `search_docs`. Se nenhuma dessas estiver disponível, chama a primeira ferramenta, sem
    argumentos.

    Args:
        user: Última mensagem do usuário.
        names: Nomes das ferramentas de função oferecidas ao modelo.
    """
    low = user.lower()
    if "now" in names and re.search(r"\b(hora|horas|data|hoje|agora)\b", low):
        return {"name": "now", "args": {}}
    if "geocode" in names and re.search(r"\b(onde|endere[cç]o|rua|mapa|bairro|fica)\b", low):
        return {"name": "geocode", "args": {"address": user[:200]}}
    if "search_docs" in names:
        return {"name": "search_docs", "args": {"query": user[:200]}}
    return {"name": names[0], "args": {}}


def demo_answer(user: str, messages: list[BaseMessage]) -> str:
    """Monta a resposta final de demonstração, avisando que é o modo LLM_FAKE=1.

    Se algum resultado de ferramenta tiver uma fonte numerada (`[n] título`), cita a primeira
    que achar. Senão, usa o último resultado: vazio (`status: empty`) dá a mensagem de nada
    encontrado; outro dá a primeira linha dele. Sem resultado de ferramenta, repete a mensagem
    do usuário.

    Args:
        user: Última mensagem do usuário.
        messages: Mensagens da chamada, onde estão os resultados de ferramenta.

    Returns:
        O texto da resposta.
    """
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
