"""Testa o registro de ferramentas do chat do template: esquemas strict da OpenAI, geocode, search_docs, now, tempo-limite e orçamento."""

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
    """Percorre um JSON Schema e confere as exigências do modo strict da OpenAI em cada nível.

    Nenhum ``default``; todo objeto com ``properties`` tem ``additionalProperties: false`` e
    lista todas as propriedades em ``required``.
    """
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
    """Garante que os esquemas das ferramentas registradas, da decisão do roteador e do veredito de escopo seguem o modo strict da OpenAI.

    O LLM falso aceita qualquer esquema e o modo strict da OpenAI não; o erro aparece aqui.
    """
    for spec in REGISTRY.values():
        _assert_strict(spec.openai_schema()["function"]["parameters"])
    for model in (Decision, ScopeVerdict):
        _assert_strict(openai_strict_schema(model))


def make_ctx(handler=None, **overrides) -> ToolContext:
    """Monta um ToolContext de teste com HTTP falso.

    Args:
        handler: função que recebe o ``httpx.Request`` e devolve a resposta; sem ela, todo
            pedido recebe 500.
        **overrides: campos de Settings repassados a ``make_settings``.
    """
    transport = httpx.MockTransport(handler or (lambda request: httpx.Response(500)))
    return ToolContext(chat_id="c", settings=make_settings(**overrides),
                       http=httpx.AsyncClient(transport=transport))


async def test_geocode_returns_map_points():
    """Garante que geocode consulta o MapTiler e devolve o ponto (lat, lon, rótulo) para o mapa e uma citação do tipo tool."""

    def handler(request: httpx.Request) -> httpx.Response:
        """Responde como o MapTiler com um único lugar."""
        assert request.url.host == "api.maptiler.com"
        return httpx.Response(200, json={"features": [
            {"center": [-43.17, -22.90], "place_name": "Praça Central, Rio de Janeiro"}]})

    result = await run_tool("geocode", {"address": "Praça Central", "limit": None},
                            make_ctx(handler, maptiler_api_key="test-key"))
    assert result.status == "ok"
    assert result.display == {"points": [{"lat": -22.90, "lon": -43.17, "label": "Praça Central, Rio de Janeiro"}]}
    assert result.citations[0].kind == "tool"


async def test_geocode_without_key_is_an_error_outside_demo():
    """Garante que geocode sem chave do MapTiler e fora do modo de demonstração devolve status error."""
    result = await run_tool("geocode", {"address": "x"}, make_ctx(llm_fake=False))
    assert result.status == "error"


async def test_search_docs_with_empty_index():
    """Garante que search_docs sem índice do RAG devolve status empty."""
    result = await run_tool("search_docs", {"query": "qualquer"}, make_ctx())
    assert result.status == "empty"


async def test_unknown_tool_and_now():
    """Garante que uma ferramenta desconhecida devolve error e que now responde a hora atual ("Agora:")."""
    assert (await run_tool("nope", {}, make_ctx())).status == "error"
    assert "Agora:" in (await run_tool("now", {"timezone": None}, make_ctx())).for_model


class NoArgs(BaseModel):
    """Argumentos vazios das ferramentas de teste."""

    pass


async def test_slow_tool_times_out():
    """Garante que uma ferramenta que passa do tempo-limite devolve error com a instrução para o modelo não responder de memória."""

    @tool(description="Ferramenta lenta de teste.", name="slow_tool")
    async def slow_tool(args: NoArgs, ctx: ToolContext) -> ToolResult:
        """Espera 5 s antes de responder, mais que o tempo-limite do teste."""
        await asyncio.sleep(5)
        return ToolResult(for_model="nunca chega")

    try:
        result = await run_tool("slow_tool", {}, make_ctx(tool_timeout_s=0.05))
    finally:
        unregister("slow_tool")
    assert result.status == "error"
    assert "não respondeu" in result.for_model and "Não responda de memória" in result.for_model


async def test_budget_exceeded_inside_a_tool_is_not_swallowed():
    """Garante que run_tool deixa BudgetExceeded chegar a quem chamou em vez de virar status error."""

    @tool(description="Ferramenta que estoura o orçamento.", name="pricey_tool")
    async def pricey_tool(args: NoArgs, ctx: ToolContext) -> ToolResult:
        """Sempre levanta BudgetExceeded."""
        raise BudgetExceeded(spent=10, estimate=10, budget=15)

    try:
        with pytest.raises(BudgetExceeded):
            await run_tool("pricey_tool", {}, make_ctx())
    finally:
        unregister("pricey_tool")
