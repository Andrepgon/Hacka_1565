"""Testa que o app sobe com um .env ruim e com o banco fora do ar (sobe em modo degradado)."""

from app.main import create_app, health_report
from app.settings import Settings
from app.store import MemoryStore
from tests.conftest import make_settings


def test_empty_env_values_fall_back_to_defaults(monkeypatch):
    """Garante que variáveis vazias (``KEY=``) caem no valor padrão de Settings em vez de quebrar."""
    # O .env.example vem com linhas `KEY=`; copiá-lo sem mudar nada não pode quebrar o import.
    for name in ("TURN_BUDGET_USD", "LLM_FAKE", "MODEL_ROUTER", "AGENT_MAX_ROUNDS", "TOOL_TIMEOUT_S"):
        monkeypatch.setenv(name, "")
    s = Settings(_env_file=None)
    assert s.turn_budget_usd == 0.20
    assert s.model_router == "openai:gpt-5.4-mini"
    assert s.agent_max_rounds == 5


class BrokenStore(MemoryStore):
    """Store que falha na inicialização, como um banco fora do ar."""

    async def init(self) -> None:
        """Sempre levanta OSError, simulando conexão recusada."""
        raise OSError("connection refused")


async def test_unreachable_store_falls_back_to_memory():
    """Garante que, se o store falha no boot, o app troca para MemoryStore e o /health diz degraded com o motivo."""
    app = create_app(make_settings(), store=BrokenStore())
    async with app.router.lifespan_context(app):
        services = app.state.services
        assert type(services.store) is MemoryStore
        report = await health_report(services)
        assert report["status"] == "degraded"
        assert "BrokenStore failed at boot" in report["checks"]["store"]
