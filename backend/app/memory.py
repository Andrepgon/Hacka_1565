"""Conversation memory: trim history by tokens and keep an incremental summary.

Messages here are plain dicts: {"role": "user" | "assistant", "content": str}.
"""

SUMMARY_TRIGGER_NOTE = (
    "Você só vê o histórico recente desta conversa. Se pedirem algo muito antigo, "
    "diga que não tem esse trecho e peça para repetir."
)


def estimate_tokens(text: str) -> int:
    """Cheap estimate (~4 chars per token). Good enough for budgets and trimming."""
    return len(text) // 4 + 1


def _tokens(message: dict) -> int:
    return estimate_tokens(message.get("content") or "") + 4  # role/format overhead


def trim_history(messages: list[dict], max_tokens: int) -> tuple[list[dict], list[dict]]:
    """Keep the newest whole turns that fit in `max_tokens`.

    The last user message and everything after it are always kept. Older
    messages are grouped into turns (each starts at a user message) and added
    back newest first while they fit. Returns (kept, dropped).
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
    """Prompt for the incremental summary (append-only, cheap model)."""
    from app.agent.prompts import render
    from app.guardrails import fence

    lines = "\n".join(f"{m['role']}: {m['content']}" for m in dropped)
    return [
        {"role": "system", "content": render("summary")},
        {"role": "user", "content": f"Resumo anterior:\n{fence(previous or '(vazio)')}\n\n"
                                    f"Mensagens novas para incorporar:\n{fence(lines)}"},
    ]
