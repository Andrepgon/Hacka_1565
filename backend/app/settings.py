"""Configurações do app, lidas das variáveis de ambiente e dos arquivos .env opcionais.

Os nomes seguem docs/CONTRATO.md: cada campo corresponde à variável de mesmo nome em maiúsculas
(`llm_fake` ↔ `LLM_FAKE`). Todo campo tem padrão, então o app sobe sem configuração nenhuma
(LLM_FAKE=1 roda sem chave da OpenAI).
"""

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]
DEFAULT_FRONT_DIST = BACKEND_DIR.parent / "front" / "dist"


class Settings(BaseSettings):
    """Configuração do processo, montada uma vez por `get_settings()` (os testes criam a sua).

    Variável de ambiente vence os arquivos .env. Alguns campos só são lidos pela pilha do chat do template
    (app/agent, app/api/chat.py, app/store.py, app/tools); os campos `supabase_*` não são lidos por nenhum
    código de app/.

    Attributes:
        openai_api_key: Chave da OpenAI; vazia, as chamadas reais ao LLM (modelo de linguagem) não funcionam.
        model_router: Cascata do papel "router", no formato `provedor:modelo,provedor:modelo`. A visão do
            pré-dado também usa este papel.
        model_answer: Cascata do papel "answer".
        model_embeddings: Cascata do papel "embeddings" (vetores do RAG do template).
        model_web_search: Cascata do papel "web_search"; vazia, usa `model_router`.
        llm_fake: Troca o provedor pelo modelo falso, sem rede e sem chave.
        llm_timeout_s: Tempo máximo de uma chamada ao LLM, em segundos.
        app_scope: Escopo do assistente em uma frase, usado nos prompts do chat do template; vazio desliga a
            guarda de escopo.
        turn_budget_usd: Teto de custo por turno do chat do template, em dólares. Só vale onde um
            CostLedger é criado (app/agent/turn.py).
        agent_max_rounds: Máximo de rodadas de ferramentas por turno do chat do template (1 a 12).
        tool_timeout_s: Tempo máximo de uma chamada de ferramenta do chat, em segundos.
        history_max_tokens: Teto de tokens do histórico do chat do template; o que passa disso é cortado
            (`trim_history`) antes de ir ao modelo.
        estimate_output_tokens: Tokens de saída supostos na estimativa de custo feita antes de uma chamada
            com CostLedger (só o chat do template passa um).
        database_url: URL do Postgres (pooler do Supabase). Vazia, o pré-dado e o pós-dado ficam em memória
            e os chats vão para `sqlite_path` ou para a memória.
        sqlite_path: Arquivo SQLite opcional para os chats do template quando não há DATABASE_URL.
        maptiler_api_key: Chave pública do MapTiler (mapas), entregue ao navegador por /api/config.
        front_dist: Pasta do build do front React do template; se tiver index.html, é servida na rota coringa.
        salas_por_visitante: Liga a demonstração separada por navegador (app/salas.py).
    """

    model_config = SettingsConfigDict(
        # Primeiro o .env um nível acima de backend/ (raiz do produto), depois backend/.env.
        # O pydantic-settings dá prioridade ao arquivo POSTERIOR, então backend/.env vence chave a chave.
        env_file=(BACKEND_DIR.parent / ".env", BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        # `CHAVE=` (vazia, como no .env.example) quer dizer "use o padrão", não "texto vazio".
        env_ignore_empty=True,
        extra="ignore",
    )

    # --- LLM ---
    openai_api_key: str = ""
    model_router: str = "openai:gpt-5.4-mini"
    model_answer: str = "openai:gpt-5.5"
    model_embeddings: str = "openai:text-embedding-3-small"
    # Papel extra opcional; vazio quer dizer "use MODEL_ROUTER" (modelo barato com busca na web)
    model_web_search: str = ""
    llm_fake: bool = False
    llm_timeout_s: float = 60.0

    # --- produto ---
    app_scope: str = ""  # uma frase; vazio desliga a guarda de escopo
    turn_budget_usd: float = 0.20
    agent_max_rounds: int = Field(default=5, ge=1, le=12)
    tool_timeout_s: float = Field(default=30.0, gt=0)  # uma chamada de ferramenta; passou disso, status=error
    history_max_tokens: int = 12_000
    estimate_output_tokens: int = 1_500  # usado na checagem de custo antes da chamada

    # --- armazenamento ---
    database_url: str = ""  # Postgres (pooler do Supabase); vazio = sem Postgres
    sqlite_path: str = ""  # arquivo SQLite opcional para os chats quando não há DATABASE_URL

    # --- integrações ---
    maptiler_api_key: str = ""
    supabase_url: str = ""
    supabase_anon_key: str = ""
    supabase_service_role_key: str = ""

    # --- entrega das telas ---
    front_dist: Path = DEFAULT_FRONT_DIST
    # Uma demonstração privada por navegador (app/salas.py). SALAS_POR_VISITANTE=0: todos dividem um estado.
    salas_por_visitante: bool = True

    @property
    def turn_budget_micros(self) -> int:
        """Teto de custo por turno em micro-USD inteiros (milionésimos de dólar), arredondado."""
        return int(round(self.turn_budget_usd * 1_000_000))

    def cascade_for(self, role: str) -> str:
        """Devolve o texto bruto da cascata de modelos de um papel (`provedor:modelo,provedor:modelo`).

        Args:
            role: Papel do modelo: "router", "answer", "embeddings" ou "web_search".

        Returns:
            A cascata configurada; para "web_search" vazio, a do "router".

        Raises:
            LookupError: Papel fora dos quatro conhecidos.
        """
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
    """Devolve as configurações do processo, lidas na primeira chamada e reaproveitadas depois (cache)."""
    return Settings()
