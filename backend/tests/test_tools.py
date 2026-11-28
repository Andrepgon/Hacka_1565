import asyncio

import httpx
import pytest
from pydantic import BaseModel

from app.agent.router import Decision
from app.cost import BudgetExceeded
from app.guardrails import ScopeVerdict
from app.llm import openai_strict_schema
from app.tools.base import ToolContext, ToolResult
from app.tools.registry import REGISTRY, run_tool, tool, unregister
from conftest import make_settings


def _assert_strict(node):
    if isinstance(node, dict):
        assert "default" not in node
        if "properties" in node:
            assert node["additionalProperties"] is False
            assert set(node["required"]) == set(node["properties"])
        for value in node.values():
            _assert_strict(value)
    elif isinstance(node, list):
        for value in node:
            _assert_strict(value)


def test_all_schemas_are_openai_strict():
    """Fakes accept any schema; OpenAI strict mode does not. Catch it here."""
    for spec in REGISTRY.values():
        _assert_strict(spec.openai_schema()["function"]["parameters"])
    for model in (Decision, ScopeVerdict):
        _assert_strict(openai_strict_schema(model))


def make_ctx(handler=None, **overrides) -> ToolContext:
    transport = httpx.MockTransport(handler or (lambda request: httpx.Response(500)))
    return ToolContext(chat_id="c", settings=make_settings(**overrides),
                       http=httpx.AsyncClient(transport=transport))


async def test_geocode_returns_map_points():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "api.maptiler.com"
        return httpx.Response(200, json={"features": [
            {"center": [-43.17, -22.90], "place_name": "Praça Central, Rio de Janeiro"}]})

    result = await run_tool("geocode", {"address": "Praça Central", "limit": None},
                            make_ctx(handler, maptiler_api_key="test-key"))
    assert result.status == "ok"
    assert result.display == {"points": [{"lat": -22.90, "lon": -43.17, "label": "Praça Central, Rio de Janeiro"}]}
    assert result.citations[0].kind == "tool"


async def test_geocode_without_key_is_an_error_outside_demo():
    result = await run_tool("geocode", {"address": "x"}, make_ctx(llm_fake=False))
    assert result.status == "error"


async def test_search_docs_with_empty_index():
    result = await run_tool("search_docs", {"query": "qualquer"}, make_ctx())
    assert result.status == "empty"


async def test_unknown_tool_and_now():
    assert (await run_tool("nope", {}, make_ctx())).status == "error"
    assert "Agora:" in (await run_tool("now", {"timezone": None}, make_ctx())).for_model


class NoArgs(BaseModel):
    pass


async def test_slow_tool_times_out():
    @tool(description="Ferramenta lenta de teste.", name="slow_tool")
    async def slow_tool(args: NoArgs, ctx: ToolContext) -> ToolResult:
        await asyncio.sleep(5)
        return ToolResult(for_model="nunca chega")

    try:
        result = await run_tool("slow_tool", {}, make_ctx(tool_timeout_s=0.05))
    finally:
        unregister("slow_tool")
    assert result.status == "error"
    assert "não respondeu" in result.for_model and "Não responda de memória" in result.for_model


async def test_budget_exceeded_inside_a_tool_is_not_swallowed():
    @tool(description="Ferramenta que estoura o orçamento.", name="pricey_tool")
    async def pricey_tool(args: NoArgs, ctx: ToolContext) -> ToolResult:
        raise BudgetExceeded(spent=10, estimate=10, budget=15)

    try:
        with pytest.raises(BudgetExceeded):
            await run_tool("pricey_tool", {}, make_ctx())
    finally:
        unregister("pricey_tool")
