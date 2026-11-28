from app.agent.router import Decision, validate_decision
from conftest import decision, post_chat, types


async def test_invalid_action_becomes_clarify(make_client):
    client, script = make_client()
    script.push("router", decision("delete_everything"))
    events = await post_chat(client, message="faça algo estranho agora")
    question = [e for e in events if e["type"] == "question"]
    assert len(question) == 1 and question[0]["text"]
    assert not script.calls_for("answer")  # nothing else ran


async def test_unparseable_router_output_becomes_clarify(make_client):
    client, script = make_client()
    script.push("router", "isto não é json")
    events = await post_chat(client, message="qualquer coisa")
    assert "question" in types(events)


def test_confirm_without_pending_is_not_allowed():
    d = validate_decision(Decision(reason="x", action="confirm"), ["answer", "agent", "clarify", "propose"])
    assert d.action == "clarify"


def test_propose_needs_summary():
    d = validate_decision(Decision(reason="x", action="propose"), ["propose", "clarify"])
    assert d.action == "clarify" and d.question


def test_router_prompt_lists_only_allowed_actions(make_client):
    from app.agent.actions import actions_prompt, allowed_actions

    without = actions_prompt(allowed_actions(has_pending=False))
    assert "- confirm:" not in without and "- agent:" in without
    assert "- confirm:" in actions_prompt(allowed_actions(has_pending=True))


async def test_suggestions_from_router(make_client):
    client, script = make_client()
    script.push("router", decision("answer", suggestions=["a", "b", "c", "d"]))
    script.push("answer", "Olá!")
    events = await post_chat(client, message="oi")
    sug = [e for e in events if e["type"] == "suggestions"]
    assert sug and sug[0]["items"] == ["a", "b", "c"]
