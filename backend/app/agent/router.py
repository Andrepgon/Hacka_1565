"""Roteador do chat do template: decisão estruturada (motivo, ação, argumentos), validada no código.

O LLM propõe, o código decide: ação fora da lista permitida, argumento obrigatório faltando ou
saída que não se converte em `Decision` viram `clarify` (uma pergunta ao usuário).
"""

from datetime import date

from pydantic import BaseModel, Field

from app.agent.actions import actions_prompt, allowed_actions
from app.agent.prompts import render
from app.agent.state import TurnDeps
from app.guardrails import FENCE_RULE, fence
from app.llm import call_model

DEFAULT_QUESTION = "Não entendi bem. Pode explicar com outras palavras o que você precisa?"
PROPOSE_QUESTION = "O que exatamente você quer que eu registre?"
# Máximo de opções de uma pergunta de clarify.
MAX_OPTIONS = 4
# Máximo de sugestões de próximo pedido por resposta.
MAX_SUGGESTIONS = 3
# Quantas mensagens recentes do histórico o roteador recebe.
ROUTER_HISTORY = 6


# Saída estruturada do roteador. Sem docstring de propósito: o pydantic põe a docstring da classe
# no JSON schema que o modelo recebe, e as descrições dos campos já são o texto para o modelo.
# Campos: reason (motivo), action (nome de uma ação permitida), question/options (só clarify),
# summary (só propose), query (só agent) e suggestions (próximos pedidos curtos).
class Decision(BaseModel):
    # `reason` vem PRIMEIRO para o modelo pensar antes de escolher a ação.
    reason: str = Field(description="Pense em 1-3 frases: o que o usuário quer, se precisa de dados, se falta algo.")
    action: str = Field(description="Nome de UMA das ações permitidas listadas no prompt.")
    question: str | None = Field(default=None, description="Só para clarify: a pergunta ao usuário.")
    options: list[str] | None = Field(default=None, description="Só para clarify: até 4 respostas curtas.")
    summary: str | None = Field(default=None, description="Só para propose: o que será feito, em uma frase.")
    query: str | None = Field(default=None, description="Só para agent: o que pesquisar, em poucas palavras.")
    suggestions: list[str] | None = Field(default=None, description="Até 3 próximos pedidos curtos do usuário.")


def validate_decision(decision: Decision | None, allowed: list[str]) -> Decision:
    """Aplica as regras do código à decisão do modelo e devolve uma decisão sempre executável.

    - Sem decisão ou ação fora de `allowed`: vira `clarify` com `DEFAULT_QUESTION`.
    - `propose` sem resumo: vira `clarify` com `PROPOSE_QUESTION`.
    - `clarify` sem pergunta: recebe `DEFAULT_QUESTION`.
    - `options` e `suggestions` são cortadas em `MAX_OPTIONS` e `MAX_SUGGESTIONS`; lista vazia vira None.

    Args:
        decision: Decisão convertida da saída do modelo, ou None se não deu para converter.
        allowed: Ações aceitas neste turno.

    Returns:
        A mesma decisão, ajustada no lugar, ou uma decisão nova de `clarify`.
    """
    if decision is None or decision.action not in allowed:
        return Decision(reason="decisão inválida; pedindo esclarecimento", action="clarify",
                        question=DEFAULT_QUESTION)
    if decision.action == "propose" and not (decision.summary or "").strip():
        return Decision(reason="proposta sem resumo", action="clarify", question=PROPOSE_QUESTION)
    if decision.action == "clarify" and not (decision.question or "").strip():
        decision.question = DEFAULT_QUESTION
    decision.options = (decision.options or [])[:MAX_OPTIONS] or None
    decision.suggestions = (decision.suggestions or [])[:MAX_SUGGESTIONS] or None
    return decision


def describe_pending(pending: dict | None) -> str:
    """Devolve o texto da proposta pendente para o prompt: "nenhuma" ou o resumo cercado por `<dados>`."""
    if not pending:
        return "nenhuma"
    return fence(pending["summary"])


async def decide(message: str, history: list[dict], pending: dict | None, deps: TurnDeps) -> Decision:
    """Pede ao modelo do papel `router` a decisão do turno e devolve a decisão validada.

    O prompt `router.md` recebe o escopo (APP_SCOPE ou "assistente geral"), as ações permitidas,
    a proposta pendente e a data de hoje. O modelo vê só as últimas `ROUTER_HISTORY` mensagens.

    Args:
        message: Mensagem atual do usuário.
        history: Histórico já cortado, sem a mensagem atual.
        pending: Proposta pendente do chat, ou None. Com proposta, `confirm` e `cancel` entram
            nas ações permitidas.
        deps: Dependências do turno (configurações e controle de custo).

    Returns:
        A `Decision` depois de `validate_decision`.

    Raises:
        BudgetExceeded: A chamada passaria do orçamento do turno.
        ModelUnavailableError: Todos os modelos do papel `router` falharam.
        ModelConfigError: O papel `router` não está configurado.
    """
    allowed = allowed_actions(has_pending=pending is not None)
    system = render(
        "router",
        scope=deps.settings.app_scope or "assistente geral",
        actions=actions_prompt(allowed),
        pending=describe_pending(pending),
        fence_rule=FENCE_RULE,
        today=date.today().isoformat(),
    )
    messages = [{"role": "system", "content": system}, *history[-ROUTER_HISTORY:],
                {"role": "user", "content": message}]
    result = await call_model("router", messages, schema=Decision, ledger=deps.ledger)
    return validate_decision(result.parsed, allowed)
