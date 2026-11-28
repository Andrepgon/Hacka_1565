"""App settings, read from environment variables (and an optional .env file).

Names match CONTRATO.md. Every field has a default so the app boots with no
configuration at all (use LLM_FAKE=1 to run without an OpenAI key).
"""

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]
DEFAULT_FRONT_DIST = BACKEND_DIR.parent / "front" / "dist"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        # .env one level above backend/ (the product root), then backend/.env.
        # pydantic-settings gives priority to the LATER file, so backend/.env wins per key.
        env_file=(BACKEND_DIR.parent / ".env", BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        # `KEY=` (empty, as in .env.example) means "use the default", not "empty string".
        env_ignore_empty=True,
        extra="ignore",
    )

    # --- LLM ---
    openai_api_key: str = ""
    model_router: str = "openai:gpt-5.4-mini"
    model_answer: str = "openai:gpt-5.5"
    model_embeddings: str = "openai:text-embedding-3-small"
    # Optional extra role; empty means "use MODEL_ROUTER" (cheap model with web search)
    model_web_search: str = ""
    llm_fake: bool = False
    llm_timeout_s: float = 60.0

    # --- product ---
    app_scope: str = ""  # one sentence; empty disables the scope guard
    turn_budget_usd: float = 0.20
    agent_max_rounds: int = Field(default=5, ge=1, le=12)
    tool_timeout_s: float = Field(default=30.0, gt=0)  # one tool call; past it the tool returns status=error
    history_max_tokens: int = 12_000
    estimate_output_tokens: int = 1_500  # used by the cost pre-check

    # --- storage ---
    database_url: str = ""  # Postgres (Supabase pooler); empty = no Postgres
    sqlite_path: str = ""  # optional SQLite file for chats when there is no DATABASE_URL

    # --- integrations ---
    maptiler_api_key: str = ""
    supabase_url: str = ""
    supabase_anon_key: str = ""
    supabase_service_role_key: str = ""

    # --- serving ---
    front_dist: Path = DEFAULT_FRONT_DIST
    # One private demo per browser (app/salas.py). SALAS_POR_VISITANTE=0: everyone shares one state.
    salas_por_visitante: bool = True

    @property
    def turn_budget_micros(self) -> int:
        return int(round(self.turn_budget_usd * 1_000_000))

    def cascade_for(self, role: str) -> str:
        """Raw cascade string (`provider:model,provider:model`) for a role."""
        by_role = {
            "router": self.model_router,
            "answer": self.model_answer,
            "embeddings": self.model_embeddings,
            "web_search": self.model_web_search or self.model_router,
        }
        if role not in by_role:
            raise LookupError(f"unknown model role: {role!r}")
        return by_role[role]


@lru_cache
def get_settings() -> Settings:
    return Settings()
