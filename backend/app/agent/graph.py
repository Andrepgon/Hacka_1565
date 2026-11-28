"""Grafo de um turno do chat do template (StateGraph do LangGraph).

    START -> scope -> understand -> answer | agent | clarify | propose | confirm | cancel -> END
                 \\-> END (recusado)

- Os nós mandam eventos SSE (Server-Sent Events) pelo stream writer do LangGraph
  (`stream_mode="custom"`); `turn.py` os repassa ao cliente.
- As dependências chegam como contexto de execução (`TurnDeps`) e nunca vão para o checkpoint.
- O checkpointer (em memória, `thread_id = chat_id`) guarda o estado do último turno, que dá para
  inspecionar com `graph.get_state(config)`. O que precisa durar (mensagens, proposta pendente)
  fica no ChatStore.

Este grafo só atende `POST /api/chat`; nenhuma tela do Olho na Pista o usa.
"""

import logging
import uuid
from datetime import UTC, date, datetime, timedelta

from langgraph.checkpoint.memory import InMemorySaver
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

# Validade de uma proposta: passado esse tempo, `confirm` descarta a proposta em vez de executar.
PROPOSAL_TTL = timedelta(minutes=10)
# Tamanho mínimo, em caracteres, de cada pedaço de texto pronto enviado por emit_text.
TEXT_CHUNK = 32

REFUSAL_OUT_OF_SCOPE = "Isso foge do que eu consigo ajudar aqui. Posso ajudar com: {scope}."
REFUSAL_UNVERIFIED = "Não consegui verificar o assunto da mensagem agora. Tente de novo em instantes."


def emit_text(writer, text: str) -> None:
    """Envia um texto já pronto como eventos `text.delta`, em pedaços cortados só nos espaços.

    Cada pedaço tem pelo menos `TEXT_CHUNK` caracteres, menos o último. Como o corte é sempre
    depois de um espaço, nenhuma palavra nem marcador `[n]` sem espaço interno chega partido.
    A concatenação dos pedaços reproduz o texto exato. Texto vazio não gera evento.

    Args:
        writer: Função que recebe um evento cru (o stream writer do LangGraph ou o `emit` do laço).
        text: Texto final da resposta.
    """
    words = text.split(" ")
    piece = ""
    for i, word in enumerate(words):
        last = i == len(words) - 1
        piece += word if last else word + " "
        if piece and (len(piece) >= TEXT_CHUNK or last):
            writer(ev("text.delta", text=piece))
            piece = ""


def read_decision(state: TurnState) -> Decision:
    """Devolve a decisão do roteador guardada no estado (um dicionário) de volta como `Decision`."""
    return Decision.model_validate(state["decision"])


# ---------------------------------------------------------------------------
# Nós
# ---------------------------------------------------------------------------


async def scope_node(state: TurnState, runtime: Runtime[TurnDeps]) -> dict:
    """Aplica a trava de escopo (APP_SCOPE) à mensagem e devolve se o turno foi recusado.

    O classificador não roda (e o turno segue) quando APP_SCOPE está vazio, quando a ação veio de
    um botão (`confirm` ou `cancel`), quando há proposta pendente ou quando a mensagem tem até 3
    palavras. Nos outros casos, `guardrails.check_scope` decide; sem veredito, o turno é recusado
    (falha fechada).

    Args:
        state: Estado do turno; usa `message`, `forced_action` e `pending`.
        runtime: Contexto de execução com as configurações e o controle de custo.

    Returns:
        `{"refused": False}` quando o turno segue. Na recusa, `{"refused": True, "answer": texto}`
        e um evento `refusal` com motivo `out_of_scope` (fora do escopo) ou `scope_unverified`
        (não deu para verificar).

    Raises:
        BudgetExceeded: O classificador passaria do orçamento do turno.
        ModelConfigError: O papel `router` do LLM não está configurado.
    """
    deps = runtime.context
    scope = deps.settings.app_scope
    message = state.get("message", "")
    # Pula o classificador: sem escopo, botão, resposta a uma proposta ou mensagem muito curta.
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
    """Escolhe a ação do turno e devolve `{"decision": ...}` com a `Decision` validada, como dicionário.

    Com ação forçada (botão), não chama o LLM: a ação passa pela mesma validação de uma decisão
    do roteador. Sem ação forçada, chama `router.decide` e emite os eventos de passo `route`.

    Args:
        state: Estado do turno; usa `forced_action`, `message`, `history` e `pending`.
        runtime: Contexto de execução do turno.

    Raises:
        BudgetExceeded: A chamada ao roteador passaria do orçamento do turno.
        ModelUnavailableError: Todos os modelos do papel `router` falharam.
        ModelConfigError: O papel `router` não está configurado.
    """
    forced = state.get("forced_action")
    # Um botão escolheu a ação: sem LLM, então sem risco de injeção pelo texto.
    if forced:
        # A API só deixa passar BUTTON_ACTIONS, e os nós delas tratam o caso "nada pendente".
        # Outro valor forçado (chamada direta a run_turn) é validado como decisão do roteador:
        # fora de allowed_actions vira clarify; propose sem resumo vira clarify.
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
    """Responde direto, sem ferramentas, e devolve `{"answer": texto, "sources": []}`.

    Usa o prompt `answer.md` com o resumo da conversa cercado por `<dados>` e transmite o texto
    ao cliente conforme o modelo gera (eventos `text.delta`).

    Args:
        state: Estado do turno; usa `summary`, `history` e `message`.
        runtime: Contexto de execução do turno.

    Raises:
        BudgetExceeded: A chamada passaria do orçamento do turno.
        ModelUnavailableError: Todos os modelos do papel `answer` falharam.
        ModelConfigError: O papel `answer` não está configurado.
    """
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
    """Pesquisa com ferramentas pelo laço agêntico e devolve `{"answer": texto, "sources": fontes}`.

    Passa como dica de busca o `query` da decisão do roteador (ou a própria pergunta, se vazio).
    Depois do laço, emite um evento `source` por fonte citada e o texto em pedaços (`emit_text`).

    Args:
        state: Estado do turno; usa `chat_id`, `message`, `history`, `summary` e `decision`.
        runtime: Contexto de execução do turno.

    Raises:
        BudgetExceeded: Uma chamada ao modelo ou a uma ferramenta passaria do orçamento.
        ModelUnavailableError: Todos os modelos do papel `answer` falharam.
        ModelConfigError: O papel `answer` não está configurado.
    """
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
    """Emite um evento `question` e devolve `{"answer": pergunta}`; a pergunta nunca sai vazia.

    Texto vazio vira `DEFAULT_QUESTION`, mesmo que `validate_decision` já tenha tratado esse caso.
    As opções vazias são descartadas e as que sobram são cortadas em `MAX_OPTIONS`.

    Args:
        text: Pergunta ao usuário.
        options: Respostas curtas sugeridas; sem nenhuma válida, o evento vai sem opções.
    """
    text = (text or "").strip() or DEFAULT_QUESTION
    options = [o for o in (options or []) if o and o.strip()][:MAX_OPTIONS] or None
    get_stream_writer()(ev("question", id=uuid.uuid4().hex[:12], text=text, options=options))
    return {"answer": text}


async def clarify(state: TurnState, runtime: Runtime[TurnDeps]) -> dict:
    """Faz ao usuário a pergunta da decisão do roteador e devolve `{"answer": pergunta}`."""
    d = read_decision(state)
    return ask(d.question, d.options)


async def propose(state: TurnState, runtime: Runtime[TurnDeps]) -> dict:
    """Guarda uma proposta pendente no chat, emite o evento `proposal` e devolve o texto de aviso.

    A proposta tem tipo `request`, o resumo da decisão, a mensagem do usuário como detalhe e
    validade de `PROPOSAL_TTL`. Só é executada num turno seguinte, pelo nó `confirm`.

    Args:
        state: Estado do turno; usa `decision`, `message` e `chat_id`.
        runtime: Contexto de execução com o ChatStore.

    Returns:
        `{"answer": "Proposta aguardando confirmação: ..."}`. Sem resumo na decisão, não grava
        nada e devolve a pergunta `PROPOSE_QUESTION` (via `ask`).
    """
    deps = runtime.context
    d = read_decision(state)
    # Nada a confirmar: pergunta em vez de gravar uma proposta incompleta.
    if not (d.summary or "").strip():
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
    """Executa a proposta pendente, se ainda valer, e devolve `{"answer": texto}`.

    Sem proposta, só avisa. Proposta vencida é apagada sem executar. Proposta válida passa por
    `commit.commit_proposal` (grava em `app_records`), é apagada do chat, e a resposta é
    "Feito: <resumo>. Protocolo <8 primeiros caracteres do id do registro>." Esse número é o id do
    registro em `app_records`, não um protocolo do 1746. O texto sai em pedaços (`emit_text`).

    Args:
        state: Estado do turno; usa `pending` e `chat_id`.
        runtime: Contexto de execução com o ChatStore.
    """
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
    """Apaga a proposta pendente do chat (exista ou não) e devolve `{"answer": texto}` de aviso."""
    deps = runtime.context
    text = "Ok, cancelei." if state.get("pending") else "Não há nada pendente para cancelar."
    await deps.store.update_chat(state["chat_id"], pending=None)
    emit_text(get_stream_writer(), text)
    return {"answer": text}


# ---------------------------------------------------------------------------
# Grafo
# ---------------------------------------------------------------------------

# Um nó por ação de actions.ACTIONS, com o mesmo nome; o assert falha no import se faltar algum.
ACTION_NODES = {"answer": answer, "agent": agent, "clarify": clarify,
                "propose": propose, "confirm": confirm, "cancel": cancel}
assert set(ACTION_NODES) == set(ACTIONS), "every action needs a node with the same name"


def after_scope(state: TurnState) -> str:
    """Devolve o próximo nó depois da trava de escopo: END se o turno foi recusado, senão `understand`."""
    return END if state.get("refused") else "understand"


def route(state: TurnState) -> str:
    """Devolve o nome do nó da ação escolhida; uma ação sem nó cai em `clarify`."""
    action = state["decision"]["action"]
    return action if action in ACTION_NODES else "clarify"


def build_graph():
    """Monta e compila o grafo do turno, com checkpointer em memória, e devolve o grafo compilado.

    Chamado uma vez no boot (`main.create_app`); o grafo fica em `Services.graph`.
    """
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
