"""Testa app.llm.call_model, a porta única do LLM: cascata de modelos, saída estruturada validada no código, streaming e modo de demonstração."""

from pydantic import BaseModel

from app.cost import CostLedger, Prices
from app.fake_llm import FakeScript
from app.llm import call_model, make_llm, set_llm
from conftest import make_settings


class Answer(BaseModel):
    """Esquema de saída estruturada usado no teste: um inteiro em ``value``."""

    value: int


def setup_llm(**overrides) -> FakeScript:
    """Instala um LLM falso global com as Settings de teste e devolve o roteiro onde o teste empilha as respostas."""
    script = FakeScript()
    set_llm(make_llm(make_settings(**overrides), prices=Prices.load(), script=script))
    return script


async def test_cascade_falls_back_and_records_failure():
    """Garante que, se o 1º modelo da cascata falha, a resposta vem do seguinte e a falha fica registrada no ledger."""
    script = setup_llm(model_answer="openai:gpt-5.5,openai:gpt-5.4-mini")
    script.push("answer", RuntimeError("primary down"), "ok from backup")
    ledger = CostLedger(budget_micros=1_000_000)
    result = await call_model("answer", [{"role": "user", "content": "oi"}], ledger=ledger)
    assert result.text == "ok from backup"
    assert result.model == "gpt-5.4-mini"
    assert ledger.records[0].failed_models and "gpt-5.5" in ledger.records[0].failed_models[0]


async def test_structured_output_is_validated_in_code():
    """Garante que a saída estruturada é validada pelo esquema no código (inválida vira ``parsed=None``) e que o pedido vai com json_schema strict e o nome do esquema."""
    script = setup_llm()
    script.push("router", {"value": 3}, {"value": "not a number"})
    ok = await call_model("router", [{"role": "user", "content": "x"}], schema=Answer)
    bad = await call_model("router", [{"role": "user", "content": "x"}], schema=Answer)
    assert ok.parsed == Answer(value=3)
    assert bad.parsed is None
    sent = script.calls[0].kwargs["response_format"]["json_schema"]
    assert sent["strict"] is True and sent["name"] == "Answer"


async def test_streaming_deltas_reach_callback():
    """Garante que os pedaços do streaming chegam ao on_delta e, juntos, formam o texto final."""
    script = setup_llm()
    script.push("answer", "um dois três")
    pieces: list[str] = []
    result = await call_model("answer", [{"role": "user", "content": "x"}], on_delta=pieces.append)
    assert "".join(pieces) == "um dois três" == result.text
    assert result.tokens_out == 3


async def test_demo_mode_answers_without_script():
    """Garante que, com LLM falso e roteiro vazio, call_model responde um texto de demonstração em vez de falhar."""
    setup_llm()
    result = await call_model("answer", [{"role": "user", "content": "olá"}])
    assert "demonstração" in result.text
