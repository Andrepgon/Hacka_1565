"""Boot must survive a bad .env and an unreachable database (the app comes up degraded)."""

from app.main import create_app, health_report
from app.settings import Settings
from app.store import MemoryStore
from tests.conftest import make_settings


def test_empty_env_values_fall_back_to_defaults(monkeypatch):
    # .env.example ships with `KEY=` lines; copying it as-is must not break the import.
    for name in ("TURN_BUDGET_USD", "LLM_FAKE", "MODEL_ROUTER", "AGENT_MAX_ROUNDS", "TOOL_TIMEOUT_S"):
        monkeypatch.setenv(name, "")
    s = Settings(_env_file=None)
    assert s.turn_budget_usd == 0.20
    assert s.model_router == "openai:gpt-5.4-mini"
    assert s.agent_max_rounds == 5


class BrokenStore(MemoryStore):
    async def init(self) -> None:
        raise OSError("connection refused")


async def test_unreachable_store_falls_back_to_memory():
    app = create_app(make_settings(), store=BrokenStore())
    async with app.router.lifespan_context(app):
        services = app.state.services
        assert type(services.store) is MemoryStore
        report = await health_report(services)
        assert report["status"] == "degraded"
        assert "BrokenStore failed at boot" in report["checks"]["store"]
