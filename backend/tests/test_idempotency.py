"""Testa a idempotência do chat do template pelo client_message_id, a recusa de chat ocupado e o endpoint de histórico."""

from conftest import decision, post_chat, text_of


async def test_same_client_message_id_replays_without_new_llm_call(make_client):
    """Garante que reenviar o mesmo client_message_id repete a resposta sem nova chamada ao LLM e sem duplicar mensagens no histórico."""
    client, script = make_client()
    script.push("router", decision("answer"))
    script.push("answer", "Resposta única.")
    body = {"chat_id": "c1", "message": "oi", "client_message_id": "m-1"}

    first = await post_chat(client, **body)
    calls = len(script.calls)
    second = await post_chat(client, **body)

    assert text_of(first) == text_of(second) == "Resposta única."
    assert len(script.calls) == calls
    messages = (await client.get("/api/chats/c1")).json()["messages"]
    assert [m["role"] for m in messages] == ["user", "assistant"]


async def test_busy_chat_is_rejected(make_client):
    """Garante que um chat com o lock ocupado recebe o erro chat_busy e o turno ainda termina em done."""
    client, _ = make_client()
    lock = client.app.state.services.locks["c2"]
    await lock.acquire()
    try:
        events = await post_chat(client, chat_id="c2", message="oi")
    finally:
        lock.release()
    errors = [e for e in events if e["type"] == "error"]
    assert errors and errors[0]["reason"] == "chat_busy"
    assert events[-1]["type"] == "done"


async def test_history_endpoint(make_client):
    """Garante que /api/chats/{id} dá 404 para chat inexistente e devolve as mensagens do chat, com a última resposta do assistente."""
    client, script = make_client()
    assert (await client.get("/api/chats/nope")).status_code == 404
    script.push("router", decision("answer"))
    script.push("answer", "Oi!")
    await post_chat(client, chat_id="c3", message="olá")
    data = (await client.get("/api/chats/c3")).json()
    assert data["chat_id"] == "c3"
    assert data["messages"][-1] == {"role": "assistant", "content": "Oi!"}
