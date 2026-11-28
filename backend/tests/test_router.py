"""Testa o roteador do chat do template: ação inválida ou saída ilegível vira clarify, confirm sem pendência e propose sem resumo são barrados e há no máximo 3 sugestões."""

from app.agent.router import Decision, validate_decision
from conftest import decision, post_chat, types


async def test_invalid_action_becomes_clarify(make_client):
    """Garante que uma ação desconhecida do roteador vira uma pergunta de esclarecimento e nada mais roda."""
    client, script = make_client()
    script.push("router", decision("delete_everything"))
    events = await post_chat(client, message="faça algo estranho agora")
    question = [e for e in events if e["type"] == "question"]
    assert len(question) == 1 and question[0]["text"]
    # Nada mais rodou.
    assert not script.calls_for("answer")


async def test_unparseable_router_output_becomes_clarify(make_client):
    """Garante que uma saída do roteador que não é JSON vira uma pergunta de esclarecimento."""
    client, script = make_client()
    script.push("router", "isto não é json")
    events = await post_chat(client, message="qualquer coisa")
    assert "question" in types(events)


def test_confirm_without_pending_is_not_allowed():
    """Garante que confirm fora das ações permitidas (sem pendência) vira clarify."""
    d = validate_decision(Decision(reason="x", action="confirm"), ["answer", "agent", "clarify", "propose"])
    assert d.action == "clarify"


def test_propose_needs_summary():
    """Garante que propose sem resumo vira clarify com uma pergunta."""
    d = validate_decision(Decision(reason="x", action="propose"), ["propose", "clarify"])
    assert d.action == "clarify" and d.question


def test_router_prompt_lists_only_allowed_actions(make_client):
    """Garante que o prompt do roteador só lista confirm quando há pendência e sempre lista agent."""
    from app.agent.actions import actions_prompt, allowed_actions

    without = actions_prompt(allowed_actions(has_pending=False))
    assert "- confirm:" not in without and "- agent:" in without
    assert "- confirm:" in actions_prompt(allowed_actions(has_pending=True))


async def test_suggestions_from_router(make_client):
    """Garante que as sugestões do roteador viram o evento suggestions, cortado nas 3 primeiras."""
    client, script = make_client()
    script.push("router", decision("answer", suggestions=["a", "b", "c", "d"]))
    script.push("answer", "Olá!")
    events = await post_chat(client, message="oi")
    sug = [e for e in events if e["type"] == "suggestions"]
    assert sug and sug[0]["items"] == ["a", "b", "c"]
