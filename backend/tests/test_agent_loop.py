"""Testa o laço de ferramentas do chat herdado do template (/api/chat): tool.display, fontes [n], teto de rodadas e erro da ferramenta."""

import pytest
from pydantic import BaseModel

from app.agent.loop import LIMIT_NOTE
from app.tools.base import Citation, ToolResult
from app.tools.registry import tool, unregister
from conftest import decision, post_chat, text_of, types


class LookupArgs(BaseModel):
    """Argumentos da ferramenta de teste: ``q`` é o texto da consulta."""

    q: str


@pytest.fixture
def lookup_tool():
    """Registra a ferramenta falsa ``fake_lookup`` durante o teste, entrega o nome dela e a remove no fim."""

    @tool(description="Ferramenta de teste.")
    async def fake_lookup(args: LookupArgs, ctx) -> ToolResult:
        """Devolve um resultado fixo com um cartão e uma citação "Doc A"."""
        return ToolResult(
            for_model=f"resultado para {args.q}",
            display={"cards": [{"title": "Doc A"}]},
            citations=[Citation(title="Doc A", snippet="O prazo é de 30 dias.", kind="doc")],
        )

    yield "fake_lookup"
    unregister("fake_lookup")


def call(name="fake_lookup", **args):
    """Monta uma resposta roteirizada do LLM que chama a ferramenta ``name`` (sem args, usa ``q="x"``)."""
    return {"tool_calls": [{"name": name, "args": args or {"q": "x"}}]}


async def test_tool_result_emits_display_and_sources(make_client, lookup_tool):
    """Garante que o resultado da ferramenta vira tool.display e fonte [1], que a citação inventada [7] some do texto e que o modelo recebe a evidência numerada dentro de <dados>."""
    client, script = make_client()
    script.push("router", decision("agent", query="prazo"))
    script.push("answer", call(), "O prazo é de 30 dias [1]. Isto é inventado [7].")
    events = await post_chat(client, message="qual o prazo?")

    display = [e for e in events if e["type"] == "tool.display"]
    assert display == [{**display[0], "tool": "fake_lookup", "display": {"cards": [{"title": "Doc A"}]}}]
    sources = [e for e in events if e["type"] == "source"]
    assert [(s["n"], s["title"], s["kind"]) for s in sources] == [(1, "Doc A", "doc")]
    text = text_of(events)
    assert "[1]" in text and "inventado" not in text

    steps = [e for e in events if e["type"] == "step" and e["id"].startswith("tool:")]
    assert [s["status"] for s in steps] == ["running", "done"]
    # O modelo recebeu a evidência numerada, dentro da cerca <dados>.
    tool_msg = script.calls_for("answer")[1].messages[-1].content
    assert "[1] Doc A" in tool_msg and "<dados>" in tool_msg


async def test_round_cap_forces_final_text(make_client, lookup_tool):
    """Garante que, no teto de rodadas, a última chamada vai com tool_choice="none" e o aviso LIMIT_NOTE, e o turno ainda termina com texto e done."""
    client, script = make_client(agent_max_rounds=3)
    script.push("router", decision("agent"))
    # Um modelo que nunca para de chamar ferramentas.
    script.push("answer", *[call() for _ in range(5)])
    events = await post_chat(client, message="pesquise sem parar")

    calls = script.calls_for("answer")
    assert len(calls) == 3
    assert calls[-1].kwargs.get("tool_choice") == "none"
    assert calls[0].kwargs.get("tool_choice") is None
    assert any(LIMIT_NOTE in str(m.content) for m in calls[-1].messages)
    # O turno ainda termina com texto.
    assert text_of(events)
    assert types(events)[-1] == "done"


async def test_tool_errors_go_back_to_model(make_client, lookup_tool):
    """Garante que argumentos inválidos marcam o passo da ferramenta como error e que o modelo recebe "status: error" em vez de o turno quebrar."""
    client, script = make_client()
    script.push("router", decision("agent"))
    # Argumentos inválidos: q=None.
    script.push("answer", call(q=None), "Não consegui consultar.")
    events = await post_chat(client, message="x y z w")
    steps = [e for e in events if e["type"] == "step" and e["id"].startswith("tool:")]
    assert steps[-1]["status"] == "error"
    tool_msg = script.calls_for("answer")[1].messages[-1].content
    assert "status: error" in tool_msg
