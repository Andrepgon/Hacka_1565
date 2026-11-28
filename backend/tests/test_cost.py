"""Testa os preços em micro-dólares, o teto de custo do turno (CostLedger) e o evento cost do chat do template."""

import pytest

from app.cost import BudgetExceeded, CostLedger, Prices
from conftest import decision, post_chat, types


def test_prices_in_micros_and_prefix_match():
    """Garante que o custo sai em micro-dólares, que o modelo é achado pelo prefixo (com ``openai:`` e data), que entrada em cache usa o preço de cache e que modelo desconhecido usa "default"."""
    prices = Prices({"models": {"gpt-x": {"input": 1.0, "cached_input": 0.1, "output": 4.0},
                                "default": {"input": 9.0, "output": 9.0}}})
    assert prices.cost("gpt-x", 1_000, 500) == 1_000 + 2_000
    assert prices.cost("openai:gpt-x-2026-01-01", 1_000, 0, cached_in=1_000) == 100
    # Cai no preço "default".
    assert prices.cost("unknown", 10, 10) == 180


def test_ledger_refuses_over_budget():
    """Garante que o CostLedger aceita gasto até o teto exato e levanta BudgetExceeded acima dele."""
    ledger = CostLedger(budget_micros=100)
    ledger.ensure_room(100)
    with pytest.raises(BudgetExceeded):
        ledger.ensure_room(101)


async def test_turn_over_budget_is_refused(make_client):
    """Garante que um turno sem orçamento é recusado com refusal "budget" antes de qualquer chamada ao LLM e termina em cost e done."""
    client, script = make_client(turn_budget_usd=0.000001)
    events = await post_chat(client, message="uma pergunta cara")
    refusal = [e for e in events if e["type"] == "refusal"]
    assert refusal and refusal[0]["reason"] == "budget"
    # Recusado antes de qualquer chamada sair.
    assert not script.calls
    assert types(events)[-2:] == ["cost", "done"]


async def test_cost_event_sums_calls(make_client):
    """Garante que o evento cost traz custo e tokens de entrada e saída maiores que zero depois de um turno com chamadas."""
    client, script = make_client()
    script.push("router", decision("answer"))
    script.push("answer", "uma resposta curta")
    events = await post_chat(client, message="oi")
    cost = [e for e in events if e["type"] == "cost"][0]
    assert cost["usd_micros"] > 0 and cost["tokens_in"] > 0 and cost["tokens_out"] > 0
