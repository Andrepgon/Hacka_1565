"""Router: structured decision (reason -> action -> args), validated in code.

The LLM proposes, the code decides: an action outside the allowed list, a
missing argument or output that does not parse all become `clarify`.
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
MAX_OPTIONS = 4  # options of a clarify question (front, Telegram and WhatsApp follow this cap)
MAX_SUGGESTIONS = 3  # next-step suggestions per answer
ROUTER_HISTORY = 6  # the router only needs the recent context


class Decision(BaseModel):
    # `reason` comes FIRST so the model thinks before choosing.
    reason: str = Field(description="Pense em 1-3 frases: o que o usuário quer, se precisa de dados, se falta algo.")
    action: str = Field(description="Nome de UMA das ações permitidas listadas no prompt.")
    question: str | None = Field(default=None, description="Só para clarify: a pergunta ao usuário.")
    options: list[str] | None = Field(default=None, description="Só para clarify: até 4 respostas curtas.")
    summary: str | None = Field(default=None, description="Só para propose: o que será feito, em uma frase.")
    query: str | None = Field(default=None, description="Só para agent: o que pesquisar, em poucas palavras.")
    suggestions: list[str] | None = Field(default=None, description="Até 3 próximos pedidos curtos do usuário.")


def validate_decision(decision: Decision | None, allowed: list[str]) -> Decision:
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
    if not pending:
        return "nenhuma"
    return fence(pending["summary"])


async def decide(message: str, history: list[dict], pending: dict | None, deps: TurnDeps) -> Decision:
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
