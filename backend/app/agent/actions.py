"""Lista FECHADA das ações que o roteador do chat do template pode escolher.

As descrições de `ACTIONS` entram literalmente no prompt do roteador (`router.md`), então são
texto escrito para o modelo. Para criar uma ação: acrescente-a aqui, crie em `graph.py` um nó com
o mesmo nome (um `assert` no import de `graph.py` exige isso) e, se ela precisar de argumentos,
um campo em `router.Decision`.
"""

ACTIONS: dict[str, str] = {
    "answer": "Responder direto, sem pesquisar (saudação, conversa, dúvida geral simples, algo já dito no chat).",
    "agent": "Pesquisar com ferramentas (documentos, web, mapa, data/hora) e responder com fontes.",
    "clarify": "Fazer UMA pergunta curta quando o pedido é ambíguo ou falta um dado essencial.",
    "propose": "Propor uma ação que muda algo fora do chat (registrar, enviar, salvar). Só executa depois de confirmação.",
    "confirm": "O usuário aceitou a proposta pendente.",
    "cancel": "O usuário recusou ou desistiu da proposta pendente.",
}

# Só são oferecidas ao roteador quando o chat tem uma proposta pendente.
ONLY_WITH_PROPOSAL = {"confirm", "cancel"}

# As únicas ações que um cliente pode forçar com ChatRequest.action (botões da tela).
# Elas pulam o roteador, e os nós delas tratam sozinhos o caso "nada pendente".
# A API recusa qualquer outro valor forçado com 422.
BUTTON_ACTIONS = {"confirm", "cancel"}


def allowed_actions(has_pending: bool) -> list[str]:
    """Devolve os nomes das ações que o roteador pode escolher neste turno, na ordem de `ACTIONS`.

    Args:
        has_pending: Se o chat tem uma proposta esperando `confirm` ou `cancel`. Sem proposta,
            essas duas ações ficam de fora.

    Returns:
        Lista de nomes de ação.
    """
    return [a for a in ACTIONS if has_pending or a not in ONLY_WITH_PROPOSAL]


def actions_prompt(allowed: list[str]) -> str:
    """Devolve as ações permitidas como lista em Markdown (`- nome: descrição`), uma por linha, para o prompt do roteador.

    Args:
        allowed: Nomes de ação; cada um precisa existir em `ACTIONS` (senão dá KeyError).
    """
    return "\n".join(f"- {name}: {ACTIONS[name]}" for name in allowed)
