"""Laço agêntico do chat do template: o modelo chama ferramentas e responde citando fontes [n].

A cada rodada, o modelo do papel `answer` pode chamar ferramentas. Os resultados voltam como
ToolMessages com as evidências numeradas [n]. O laço para quando o modelo responde em texto ou
ao fim de AGENT_MAX_ROUNDS rodadas: depois das ferramentas da penúltima rodada entra um aviso de
limite (`LIMIT_NOTE`), e a última roda com `tool_choice="none"`, para o turno sempre terminar em
texto. Por fim, a conferência de
citações (`guardrails.check_citations`) tira as frases cujos [n] não correspondem a nenhuma fonte.

Só o nó `agent` de `graph.py` chama este laço. Os agentes do produto (`app/pos_dado/agente.py`,
`app/rotas/agente.py`) têm laços próprios e não usam este.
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
# Caracteres de cada trecho de fonte: quanto o modelo lê e quanto o evento `source` leva à tela.
SNIPPET_FOR_MODEL = 1_500
SNIPPET_FOR_UI = 300


@dataclass
class SourceBook:
    """Numera todas as citações do turno, [1], [2], ..., somando todas as ferramentas.

    Attributes:
        items: Número da fonte (a partir de 1) para a citação correspondente.
    """

    items: dict[int, Citation] = field(default_factory=dict)

    def add(self, citations: list[Citation]) -> list[int]:
        """Dá o próximo número livre a cada citação e devolve os números dados, na mesma ordem (vazio se não houver citações)."""
        numbers = []
        for c in citations:
            n = len(self.items) + 1
            self.items[n] = c
            numbers.append(n)
        return numbers


@dataclass
class LoopResult:
    """Resultado do laço agêntico.

    Attributes:
        text: Resposta final já conferida; `EMPTY_ANSWER` se a conferência não deixou nada.
        sources: Campos dos eventos `source` (`n`, `title`, `snippet`, `url`, `kind`), só das
            fontes citadas, renumeradas a partir de 1 na ordem em que aparecem no texto.
        rounds: Quantas rodadas de modelo rodaram. Nenhum chamador do app lê este campo.
    """

    text: str
    sources: list[dict]
    rounds: int


def tool_message(result: ToolResult, numbers: list[int], book: SourceBook) -> str:
    """Monta o conteúdo da ToolMessage que o modelo lê depois de uma ferramenta.

    O texto tem o status, o `for_model` da ferramenta e, se ela trouxe citações, a lista
    "[n] título (url): trecho" cercada por `<dados>`, com cada trecho cortado em `SNIPPET_FOR_MODEL`.

    Args:
        result: Resultado da ferramenta.
        numbers: Números que o `book` deu às citações deste resultado.
        book: Numeração do turno, de onde saem título, url e trecho.

    Returns:
        As partes separadas por linha em branco.
    """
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
    """Roda o laço de ferramentas para uma pergunta e devolve a resposta conferida com as fontes.

    Emite, por ferramenta chamada, um passo `tool:<id>` (running e depois done ou error) e, se a
    ferramenta tiver o que mostrar, um evento `tool.display`. Se o modelo pedir ferramenta na
    última rodada, o pedido é ignorado (com aviso no log) e vale o texto que veio junto.

    Args:
        chat_id: Chat do turno, repassado às ferramentas em `ToolContext`.
        question: Mensagem atual do usuário.
        history: Histórico já cortado, sem a mensagem atual, como `{"role", "content"}`.
        summary: Resumo das mensagens antigas; vazio vira "(vazio)" no prompt.
        hint: O que pesquisar, segundo o roteador; vazio usa a própria pergunta.
        deps: Dependências do turno (configurações, controle de custo, cliente HTTP).
        emit: Função que recebe cada evento cru.
        tool_names: Ferramentas oferecidas ao modelo; None oferece todas as registradas.
            Nomes que não existem são ignorados.

    Returns:
        O `LoopResult` do turno.

    Raises:
        BudgetExceeded: Uma chamada ao modelo ou a uma ferramenta passaria do orçamento.
        ModelUnavailableError: Todos os modelos do papel `answer` falharam.
        ModelConfigError: O papel `answer` não está configurado.
    """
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
