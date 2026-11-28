import pytest
from pydantic import BaseModel

from app.agent.loop import LIMIT_NOTE
from app.tools.base import Citation, ToolResult
from app.tools.registry import tool, unregister
from conftest import decision, post_chat, text_of, types


class LookupArgs(BaseModel):
    q: str


@pytest.fixture
def lookup_tool():
    @tool(description="Ferramenta de teste.")
    async def fake_lookup(args: LookupArgs, ctx) -> ToolResult:
        return ToolResult(
            for_model=f"resultado para {args.q}",
            display={"cards": [{"title": "Doc A"}]},
            citations=[Citation(title="Doc A", snippet="O prazo é de 30 dias.", kind="doc")],
        )

    yield "fake_lookup"
    unregister("fake_lookup")


def call(name="fake_lookup", **args):
    return {"tool_calls": [{"name": name, "args": args or {"q": "x"}}]}


async def test_tool_result_emits_display_and_sources(make_client, lookup_tool):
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
    # the model saw the numbered evidence, fenced
    tool_msg = script.calls_for("answer")[1].messages[-1].content
    assert "[1] Doc A" in tool_msg and "<dados>" in tool_msg


async def test_round_cap_forces_final_text(make_client, lookup_tool):
    client, script = make_client(agent_max_rounds=3)
    script.push("router", decision("agent"))
    script.push("answer", *[call() for _ in range(5)])  # a model that never stops calling tools
    events = await post_chat(client, message="pesquise sem parar")

    calls = script.calls_for("answer")
    assert len(calls) == 3
    assert calls[-1].kwargs.get("tool_choice") == "none"
    assert calls[0].kwargs.get("tool_choice") is None
    assert any(LIMIT_NOTE in str(m.content) for m in calls[-1].messages)
    assert text_of(events)  # the turn still ends with text
    assert types(events)[-1] == "done"


async def test_tool_errors_go_back_to_model(make_client, lookup_tool):
    client, script = make_client()
    script.push("router", decision("agent"))
    script.push("answer", call(q=None), "Não consegui consultar.")  # invalid args
    events = await post_chat(client, message="x y z w")
    steps = [e for e in events if e["type"] == "step" and e["id"].startswith("tool:")]
    assert steps[-1]["status"] == "error"
    tool_msg = script.calls_for("answer")[1].messages[-1].content
    assert "status: error" in tool_msg
