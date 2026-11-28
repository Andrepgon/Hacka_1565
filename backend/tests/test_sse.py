import asyncio

from app.events import Emitter
from app.sse import relay
from conftest import decision, parse_sse, post_chat, types


async def test_event_order_and_envelope(make_client):
    client, script = make_client()
    script.push("router", decision("answer"))
    script.push("answer", "Olá, tudo certo por aqui.")
    events = await post_chat(client, message="oi")

    assert types(events)[0] == "turn.start" and events[0]["chat_id"]
    assert types(events)[-1] == "done"
    assert types(events)[-2] == "cost"
    assert [e["seq"] for e in events] == list(range(1, len(events) + 1))
    assert len({e["turn_id"] for e in events}) == 1
    assert "text.delta" in types(events)


async def test_model_failure_sends_error_then_done(make_client):
    client, script = make_client()
    script.push("router", decision("answer"))
    script.push("answer", RuntimeError("provider down"))
    events = await post_chat(client, message="oi")
    assert types(events)[-1] == "done"
    errors = [e for e in events if e["type"] == "error"]
    assert errors and errors[0]["reason"] == "llm_unavailable" and errors[0]["ref"]
    assert types(events).index("error") < types(events).index("done")


async def _collect(gen) -> list[str]:
    return [frame async for frame in gen]


async def test_relay_turns_unexpected_exception_into_error_then_done():
    emitter = Emitter("t1")

    async def source():
        yield emitter.make("turn.start", chat_id="c")
        raise ValueError("bug")

    frames = await _collect(relay(source(), emitter))
    events = parse_sse("".join(frames))
    assert types(events) == ["turn.start", "error", "done"]
    assert events[1]["reason"] == "internal" and len(events[1]["ref"]) == 12


async def test_relay_sends_keepalive_ping():
    emitter = Emitter("t1")

    async def slow():
        yield emitter.make("turn.start", chat_id="c")
        await asyncio.sleep(0.05)

    frames = await _collect(relay(slow(), emitter, ping_every=0.01))
    assert ": ping\n\n" in frames
    assert parse_sse("".join(frames))[-1]["type"] == "done"
