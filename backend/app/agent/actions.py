"""The CLOSED list of actions the router may choose.

Descriptions go straight into the router prompt, so write them for the model.
To add an action: add it here, add a node with the same name in graph.py,
and (if it needs args) a field in router.Decision.
"""

ACTIONS: dict[str, str] = {
    "answer": "Responder direto, sem pesquisar (saudação, conversa, dúvida geral simples, algo já dito no chat).",
    "agent": "Pesquisar com ferramentas (documentos, web, mapa, data/hora) e responder com fontes.",
    "clarify": "Fazer UMA pergunta curta quando o pedido é ambíguo ou falta um dado essencial.",
    "propose": "Propor uma ação que muda algo fora do chat (registrar, enviar, salvar). Só executa depois de confirmação.",
    "confirm": "O usuário aceitou a proposta pendente.",
    "cancel": "O usuário recusou ou desistiu da proposta pendente.",
}

# Only offered to the router when there is a pending proposal.
ONLY_WITH_PROPOSAL = {"confirm", "cancel"}

# The only actions a client may force with ChatRequest.action (UI/channel buttons).
# They skip the router and their nodes handle "nothing pending" on their own.
# Any other forced value is rejected by the API (422).
BUTTON_ACTIONS = {"confirm", "cancel"}


def allowed_actions(has_pending: bool) -> list[str]:
    return [a for a in ACTIONS if has_pending or a not in ONLY_WITH_PROPOSAL]


def actions_prompt(allowed: list[str]) -> str:
    return "\n".join(f"- {name}: {ACTIONS[name]}" for name in allowed)
