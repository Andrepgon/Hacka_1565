# backend/ — API e telas do Olho na Pista (FastAPI)

Backend do produto: recebe o que a frota de ônibus SIMULADA percebe na rua (pré-dado), grava uma linha
por problema na tabela `ocorrencias`, julga cada linha e abre chamados no 1746 SIMULADO (pós-dado),
fecha ou reabre o chamado pelo que os ônibus veem depois do reparo e monta a rota do dia das equipes.
Publicado no Railway a partir da `main` (`deploy/Dockerfile`, alvo `app.main:app`).

| Arquivo | O que faz |
|---|---|
| [`app/`](app/README.md) | Código: pré-dado, pós-dado, rotas, telas HTML e o chat herdado do template. |
| [`data/`](data/README.md) | Dados versionados: protocolos da Prefeitura, GTFS recortado, gabarito SIMULADO. |
| [`scripts/`](scripts/README.md) | Scripts de uma vez que geraram os recortes do GTFS em `data/`. |
| [`tests/`](tests/README.md) | Testes sem rede e sem chave (produto e template separados no README). |
| `pyproject.toml`, `uv.lock` | Dependências (uv) e configuração do pytest e do ruff. |
| `.gitignore` | Ignora `.venv/`, caches, `*.db`, `rag_index/` e `.env`. |

## Rodar e testar

```bash
uv sync && uv run pytest -q && uv run ruff check .
uv run python -m app.pre_dado.cli --dias 3           # simula 3 dias no terminal
LLM_FAKE=1 uv run uvicorn app.main:app --port 8000   # sem chave; no PowerShell: $env:LLM_FAKE="1"
```

Telas: `/boas-vindas` (a raiz `/` redireciona para ela), `/hoje`, `/chamados` (= `/operador`), `/rotas`.
APIs: `/api/pre-dado/*`, `/api/pos-dado/*`, `/api/rotas/*`, `/api/config` e `/health`. O site da Vercel
(`V1_Site/site/`) repassa parte delas para o Railway (`V1_Site/site/vercel.json`).

Configuração: o app lê `../.env` (raiz do repositório) e depois `backend/.env`; o segundo vence, e o
ambiente do processo vence os dois. Todo campo tem padrão (`app/settings.py`). Sem `DATABASE_URL`, pré-dado
e pós-dado ficam em memória; sem `OPENAI_API_KEY` (ou com `LLM_FAKE=1`), o julgamento usa as regras
`regras-v1`, a visão usa o detector simulado e as rotas saem pela regra.

Herdado do template `hackathon-base` e sem tela no produto: `app/agent/`, `app/tools/`, `app/rag/`,
`app/store.py`, `app/memory.py` (exceto `estimate_tokens`), `app/guardrails.py` e `app/api/chat.py`.
Contrato do template: `../docs/CONTRATO.md`. Estado de cada frente: `Olho na Pista/Pré-dado/Estado do
código do pré-dado.md`, `Olho na Pista/Pós-dado/Estado do código do pós-dado.md` e `Olho na Pista/Rotas/
Estado do código do agente de rotas.md`.
