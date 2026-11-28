"""Forced actions (UI/channel buttons) and the defenses around clarify/propose."""

from types import SimpleNamespace

import pytest

from app.agent import graph
from app.agent.actions import BUTTON_ACTIONS
from app.agent.router import DEFAULT_QUESTION, PROPOSE_QUESTION, Decision
from app.agent.turn import run_turn
from app.events import Emitter
from app.store import MemoryStore
from conftest import decision, post_chat, text_of, types


async def test_propose_then_forced_confirm(make_client):
    client, script = make_client()
    script.push("router", decision("propose", summary="Registrar poste apagado na rua A"))
    events = await post_chat(client, chat_id="c1", message="quero registrar um poste apagado")
    proposal = [e for e in events if e["type"] == "proposal"]
    assert proposal and proposal[0]["summary"] == "Registrar poste apagado na rua A"

    router_calls = len(script.calls_for("router"))
    events = await post_chat(client, chat_id="c1", action="confirm")
    assert len(script.calls_for("router")) == router_calls  # button bypasses the router
    assert "Feito" in text_of(events)

    store = client.app.state.services.store
    assert len(store.records) == 1
    assert (await store.get_chat("c1"))["pending"] is None


async def test_forced_cancel_without_pending(make_client):
    client, script = make_client()
    events = await post_chat(client, action="cancel")
    assert not script.calls  # no LLM at all
    assert "nada pendente" in text_of(events)
    assert types(events)[0] == "turn.start" and types(events)[-1] == "done"


async def test_forced_confirm_without_pending_does_not_commit(make_client):
    client, _ = make_client()
    events = await post_chat(client, action="confirm")
    assert "nada pendente" in text_of(events)
    assert client.app.state.services.store.records == []


async def test_invalid_forced_action_is_rejected(make_client):
    client, _ = make_client()
    resp = await client.post("/api/chat", json={"message": "x", "action": "drop_table"})
    assert resp.status_code == 422


# ---------------------------------------------------------------------------
# Only BUTTON_ACTIONS can be forced; everything else is checked like a router decision.
# ---------------------------------------------------------------------------

def test_button_actions_are_confirm_and_cancel():
    assert BUTTON_ACTIONS == {"confirm", "cancel"}


@pytest.mark.parametrize("action", ["answer", "agent", "clarify", "propose"])
async def test_api_rejects_non_button_forced_actions(make_client, action):
    client, script = make_client()
    resp = await client.post("/api/chat", json={"message": "x", "action": action})
    assert resp.status_code == 422
    assert not script.calls


async def _turn(client, **kwargs) -> list[dict]:
    services = client.app.state.services
    return [e async for e in run_turn(services, Emitter("t1"), **kwargs)]


async def test_forced_clarify_asks_the_default_question(make_client):
    client, script = make_client()
    events = await _turn(client, chat_id="c1", message="", action="clarify")
    questions = [e for e in events if e["type"] == "question"]
    assert questions and questions[0]["text"] == DEFAULT_QUESTION
    assert not [e for e in events if e["type"] == "error"]
    assert not script.calls_for("router")


async def test_forced_propose_without_summary_asks_and_saves_nothing(make_client):
    client, _ = make_client()
    events = await _turn(client, chat_id="c1", message="", action="propose")
    assert [e["text"] for e in events if e["type"] == "question"] == [PROPOSE_QUESTION]
    assert not [e for e in events if e["type"] in ("proposal", "error")]
    assert (await client.app.state.services.store.get_chat("c1"))["pending"] is None


async def test_forced_unknown_action_becomes_clarify(make_client):
    client, _ = make_client()
    events = await _turn(client, chat_id="c1", message="", action="drop_table")
    assert [e["text"] for e in events if e["type"] == "question"] == [DEFAULT_QUESTION]
    assert not [e for e in events if e["type"] == "error"]


def _capture(monkeypatch) -> list[dict]:
    emitted: list[dict] = []
    monkeypatch.setattr(graph, "get_stream_writer", lambda: emitted.append)
    return emitted


async def test_clarify_node_without_question_uses_default(monkeypatch):
    emitted = _capture(monkeypatch)
    state = {"decision": Decision(reason="x", action="clarify", options=list("abcdef")).model_dump()}
    out = await graph.clarify(state, SimpleNamespace(context=None))
    assert emitted[0]["type"] == "question" and emitted[0]["text"] == DEFAULT_QUESTION
    assert emitted[0]["options"] == ["a", "b", "c", "d"]  # capped at MAX_OPTIONS
    assert out["answer"] == DEFAULT_QUESTION


async def test_propose_node_without_summary_asks_instead_of_saving(monkeypatch):
    emitted = _capture(monkeypatch)
    store = MemoryStore()
    await store.ensure_chat("c1")
    state = {"chat_id": "c1", "message": "x", "decision": Decision(reason="x", action="propose").model_dump()}
    await graph.propose(state, SimpleNamespace(context=SimpleNamespace(store=store)))
    assert [e["type"] for e in emitted] == ["question"]
    assert emitted[0]["text"] == PROPOSE_QUESTION
    assert (await store.get_chat("c1"))["pending"] is None
