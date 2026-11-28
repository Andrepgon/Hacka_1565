from pydantic import BaseModel

from app.cost import CostLedger, Prices
from app.fake_llm import FakeScript
from app.llm import call_model, make_llm, set_llm
from conftest import make_settings


class Answer(BaseModel):
    value: int


def setup_llm(**overrides) -> FakeScript:
    script = FakeScript()
    set_llm(make_llm(make_settings(**overrides), prices=Prices.load(), script=script))
    return script


async def test_cascade_falls_back_and_records_failure():
    script = setup_llm(model_answer="openai:gpt-5.5,openai:gpt-5.4-mini")
    script.push("answer", RuntimeError("primary down"), "ok from backup")
    ledger = CostLedger(budget_micros=1_000_000)
    result = await call_model("answer", [{"role": "user", "content": "oi"}], ledger=ledger)
    assert result.text == "ok from backup"
    assert result.model == "gpt-5.4-mini"
    assert ledger.records[0].failed_models and "gpt-5.5" in ledger.records[0].failed_models[0]


async def test_structured_output_is_validated_in_code():
    script = setup_llm()
    script.push("router", {"value": 3}, {"value": "not a number"})
    ok = await call_model("router", [{"role": "user", "content": "x"}], schema=Answer)
    bad = await call_model("router", [{"role": "user", "content": "x"}], schema=Answer)
    assert ok.parsed == Answer(value=3)
    assert bad.parsed is None
    sent = script.calls[0].kwargs["response_format"]["json_schema"]
    assert sent["strict"] is True and sent["name"] == "Answer"


async def test_streaming_deltas_reach_callback():
    script = setup_llm()
    script.push("answer", "um dois três")
    pieces: list[str] = []
    result = await call_model("answer", [{"role": "user", "content": "x"}], on_delta=pieces.append)
    assert "".join(pieces) == "um dois três" == result.text
    assert result.tokens_out == 3


async def test_demo_mode_answers_without_script():
    setup_llm()
    result = await call_model("answer", [{"role": "user", "content": "olá"}])
    assert "demonstração" in result.text
