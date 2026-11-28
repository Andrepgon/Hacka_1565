"""Testa o corte do histórico do chat do template por tokens, a ida e volta do SQLiteStore e o /health."""

from app.main import health_report
from app.memory import trim_history
from app.store import SQLiteStore


def test_trim_keeps_last_question_and_whole_turns():
    """Garante que o corte por tokens mantém a última pergunta e só tira turnos inteiros (pergunta e resposta), começando a sobra por uma mensagem do usuário."""
    long = "x" * 4000
    history = [
        {"role": "user", "content": long}, {"role": "assistant", "content": long},
        {"role": "user", "content": "pergunta 2"}, {"role": "assistant", "content": "resposta 2"},
        {"role": "user", "content": "pergunta final " + long},
    ]
    kept, dropped = trim_history(history, max_tokens=1_300)
    assert kept[-1]["content"].startswith("pergunta final")
    assert [m["content"] for m in kept[:2]] == ["pergunta 2", "resposta 2"]
    assert len(dropped) == 2 and kept[0]["role"] == "user"


def test_trim_noop_when_it_fits():
    """Garante que um histórico que cabe no limite volta inteiro, sem nada cortado."""
    history = [{"role": "user", "content": "oi"}]
    assert trim_history(history, 100) == (history, [])


async def test_sqlite_store_roundtrip(tmp_path):
    """Garante que o SQLiteStore grava e lê de volta mensagens, fontes, resposta a um client_message_id e pendência, e que ensure_chat pode ser chamado duas vezes."""
    store = SQLiteStore(str(tmp_path / "chats.db"))
    await store.init()
    await store.ensure_chat("c")
    # Idempotente.
    await store.ensure_chat("c")
    await store.add_message("c", "user", "oi", client_message_id="m1")
    await store.add_message("c", "assistant", "olá", sources=[{"n": 1}], reply_to="m1")
    await store.update_chat("c", pending={"id": "p"}, summary="s")
    assert [m["content"] for m in await store.list_messages("c")] == ["oi", "olá"]
    assert (await store.find_reply("c", "m1"))["sources"] == [{"n": 1}]
    assert await store.has_client_message("c", "m1")
    assert (await store.get_chat("c"))["pending"] == {"id": "p"}
    assert await store.ping()
    await store.close()


async def test_health(make_client):
    """Garante que o /health diz ok com LLM falso e degraded quando o LLM falso é desligado sem chave da OpenAI."""
    client, _ = make_client()
    data = (await client.get("/health")).json()
    assert data["status"] == "ok" and data["checks"]["llm"] == "fake"

    services = client.app.state.services
    services.settings = services.settings.model_copy(update={"llm_fake": False})
    assert (await health_report(services))["status"] == "degraded"
