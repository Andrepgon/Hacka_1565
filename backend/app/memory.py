"""Memória da conversa: estimativa de tokens, corte do histórico e prompt do resumo incremental.

As mensagens aqui são dicionários simples: `{"role": "user" | "assistant", "content": str}`.

`estimate_tokens` serve ao app inteiro: o `app/llm.py` a usa para estimar os tokens do prompt
antes de qualquer chamada a `call_model` que traga controle de custo (`ledger`), de qualquer parte
do app, e para contar os tokens dos embeddings. `trim_history` e
`summary_messages` só servem ao chat do template (`app/agent/turn.py`).
"""

# Não é usada em nenhum lugar do código atual.
SUMMARY_TRIGGER_NOTE = (
    "Você só vê o histórico recente desta conversa. Se pedirem algo muito antigo, "
    "diga que não tem esse trecho e peça para repetir."
)


def estimate_tokens(text: str) -> int:
    """Devolve uma estimativa barata de tokens do texto: um token a cada 4 caracteres, mais 1.

    Não usa tokenizador; serve para orçamento de custo e corte de histórico.
    """
    return len(text) // 4 + 1


def _tokens(message: dict) -> int:
    """Devolve os tokens estimados de uma mensagem: o conteúdo mais 4 pelo papel e pelo formato."""
    return estimate_tokens(message.get("content") or "") + 4


def trim_history(messages: list[dict], max_tokens: int) -> tuple[list[dict], list[dict]]:
    """Guarda os turnos inteiros mais recentes que cabem em `max_tokens` e devolve (mantidas, cortadas).

    Se tudo cabe, nada é cortado. A última mensagem do usuário e tudo o que vem depois dela ficam
    sempre, mesmo que passem do limite. As mensagens anteriores são agrupadas em turnos (cada
    turno começa numa mensagem do usuário) e voltam, do mais novo para o mais antigo, até o
    primeiro que não cabe. As mantidas nunca começam por mensagem do assistente. Sem nenhuma
    mensagem do usuário, devolve tudo sem cortar.

    Args:
        messages: Histórico em ordem cronológica, com a mensagem atual no fim.
        max_tokens: Limite de tokens estimados (HISTORY_MAX_TOKENS).

    Returns:
        Tupla (mantidas, cortadas). As cortadas são o começo da lista original, em ordem
        cronológica; a lista é vazia quando nada foi cortado.
    """
    if sum(map(_tokens, messages)) <= max_tokens:
        return list(messages), []

    user_idx = [i for i, m in enumerate(messages) if m["role"] == "user"]
    if not user_idx:
        return list(messages), []
    last_user = user_idx[-1]
    pinned, middle = messages[last_user:], messages[:last_user]

    turns: list[list[dict]] = []
    for m in middle:
        if m["role"] == "user" or not turns:
            turns.append([])
        turns[-1].append(m)

    used = sum(map(_tokens, pinned))
    kept_turns: list[list[dict]] = []
    for turn in reversed(turns):
        cost = sum(map(_tokens, turn))
        if used + cost > max_tokens:
            break
        used += cost
        kept_turns.insert(0, turn)

    kept_middle = [m for t in kept_turns for m in t]
    while kept_middle and kept_middle[0]["role"] != "user":
        kept_middle.pop(0)
    kept = kept_middle + pinned
    dropped = middle[: len(middle) - len(kept_middle)]
    return kept, dropped


def summary_messages(previous: str, dropped: list[dict]) -> list[dict]:
    """Monta as mensagens que pedem ao modelo o resumo incremental da conversa.

    O sistema é o prompt `summary.md`. O usuário recebe o resumo anterior e as mensagens novas
    ("papel: conteúdo", uma por linha), cada bloco cercado por `<dados>`.

    Args:
        previous: Resumo atual; vazio vira "(vazio)".
        dropped: Mensagens a incorporar ao resumo.

    Returns:
        Lista com a mensagem de sistema e a de usuário.
    """
    from app.agent.prompts import render
    from app.guardrails import fence

    lines = "\n".join(f"{m['role']}: {m['content']}" for m in dropped)
    return [
        {"role": "system", "content": render("summary")},
        {"role": "user", "content": f"Resumo anterior:\n{fence(previous or '(vazio)')}\n\n"
                                    f"Mensagens novas para incorporar:\n{fence(lines)}"},
    ]
