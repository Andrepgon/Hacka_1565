"""Logs carry ids, types and counts, never message content; users never see provider errors."""

import json
import logging

from pydantic import BaseModel

from app.agent.prompts import PROMPT_VERSION
from app.agent.turn import LLM_CONFIG_MESSAGE, LLM_DOWN_MESSAGE
from app.cost import BudgetExceeded, Prices
from app.fake_llm import FakeScript
from app.guardrails import check_citations
from app.llm import call_model, make_llm, set_llm
from app.tools.base import ToolResult
from app.tools.registry import tool, unregister
from conftest import decision, make_settings, post_chat, types

SECRET_TEXT = "texto-do-usuario-que-nao-pode-ir-para-o-log"


async def test_turn_start_is_logged_with_ids_only(make_client, caplog):
    client, script = make_client()
    script.push("router", decision("answer"))
    script.push("answer", "Olá!")
    with caplog.at_level(logging.INFO, logger="app.agent.turn"):
        events = await post_chat(client, chat_id="c-log", message=SECRET_TEXT)
    turn_id = events[0]["turn_id"]
    assert f"turn start chat=c-log turn={turn_id} prompt={PROMPT_VERSION}" in caplog.messages
    assert SECRET_TEXT not in caplog.text


def test_citation_check_logs_only_the_count(caplog):
    with caplog.at_level(logging.INFO, logger="app.guardrails"):
        checked = check_citations(f"Fato com fonte [1]. Frase inventada {SECRET_TEXT} [7].", {1})
    assert checked.removed and SECRET_TEXT in checked.removed[0]  # still returned to the caller
    assert "citation check removed 1 sentence(s)" in caplog.messages
    assert SECRET_TEXT not in caplog.text


async def test_bad_structured_output_is_logged_without_the_output(caplog):
    class Answer(BaseModel):
        value: int

    script = FakeScript()
    set_llm(make_llm(make_settings(), prices=Prices.load(), script=script))
    script.push("router", {"value": SECRET_TEXT})
    with caplog.at_level(logging.WARNING, logger="app.llm"):
        result = await call_model("router", [{"role": "user", "content": "x"}], schema=Answer)
    assert result.parsed is None
    assert "structured output did not match Answer" in caplog.text
    assert SECRET_TEXT not in caplog.text


async def test_provider_error_text_never_reaches_the_user(make_client):
    client, script = make_client()
    script.push("router", decision("answer"))
    script.push("answer", RuntimeError(f"provider said {SECRET_TEXT}"))
    events = await post_chat(client, message="oi")
    error = [e for e in events if e["type"] == "error"][0]
    assert error["reason"] == "llm_unavailable" and error["message"] == LLM_DOWN_MESSAGE
    assert SECRET_TEXT not in json.dumps(events, ensure_ascii=False)
    assert types(events)[-1] == "done"


async def test_config_error_shows_a_fixed_message(make_client):
    client, _ = make_client(model_router="not-a-cascade")
    events = await post_chat(client, message="oi")
    error = [e for e in events if e["type"] == "error"][0]
    assert error["reason"] == "llm_not_configured" and error["message"] == LLM_CONFIG_MESSAGE
    assert "not-a-cascade" not in json.dumps(events, ensure_ascii=False)


class NoArgs(BaseModel):
    pass


async def test_budget_exceeded_inside_a_tool_refuses_the_turn(make_client):
    @tool(description="Ferramenta que estoura o orçamento.", name="pricey_tool")
    async def pricey_tool(args: NoArgs, ctx) -> ToolResult:
        raise BudgetExceeded(spent=10, estimate=10, budget=15)

    try:
        client, script = make_client()
        script.push("router", decision("agent"))
        script.push("answer", {"tool_calls": [{"name": "pricey_tool", "args": {}}]})
        events = await post_chat(client, message="pergunta que precisa de ferramenta")
    finally:
        unregister("pricey_tool")
    refusal = [e for e in events if e["type"] == "refusal"]
    assert refusal and refusal[0]["reason"] == "budget"
    assert types(events)[-2:] == ["cost", "done"]
