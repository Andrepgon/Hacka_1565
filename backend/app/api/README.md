# backend/app/api/ — rotas HTTP sob /api

Roteadores FastAPI que `app/main.py` monta com o prefixo `/api`. São a porta de entrada das telas para
cada frente: o pré-dado (simular a frota SIMULADA e ler `ocorrencias`), o pós-dado (julgamento, operador,
chamados no 1746 SIMULADO, baixa) e as rotas das equipes. Cada rota usa a sala do visitante
(`app/salas.py`) ou, sem cookie, o estado compartilhado. Nenhuma pede autenticação.

| Arquivo | O que faz |
|---|---|
| `pre_dado.py` | `/api/pre-dado/*`: mundo SIMULADO (ver e trocar o gabarito), uma viagem, um dia inteiro (`POST /dias`), ocorrências, evidências (capturas, eventos de sinal, imagens), revisão humana da tela Na rua e reinício. Também monta o estado `PreDado` no boot (Postgres com `DATABASE_URL`, senão memória). |
| `pos_dado.py` | `/api/pos-dado/*`: `POST /dia` (pré-dado + pós-dado), `/rodar`, `/fila`, `/decisoes` e confirmar/rejeitar, `/chamados`, `/chamados/{id}/baixa`, `/painel`, `/reiniciar` e `/teste-llm`. |
| `rotas.py` | `/api/rotas/*`: propor, ler o último plano, aprovar e refazer a rota de um órgão (contrato em `docs/contrato-rotas.md`). |
| `chat.py` | Herdado do template: `POST /api/chat` (SSE) e `GET /api/chats/{id}`. Só o front React do template (`front/`) chama; nenhuma tela do produto usa. |
| `__init__.py` | Marca o pacote. |

## Quem chama

| Rota | Tela ou cliente |
|---|---|
| `/api/pre-dado/*` | `V1_Site/site/na-rua` (pelos rewrites `/api/ao-vivo/*` do `vercel.json`), `static/hoje.html` (`/ocorrencias`), `rotas/static/rotas.html` (`/mundo`) |
| `/api/pos-dado/*` | `pos_dado/static/operador.html`, `static/hoje.html`, `V1_Site/site/chamados/index.html`, `rotas.html` (`/chamados`) |
| `/api/rotas/*` | `rotas/static/rotas.html` (servida em `/rotas`, também em iframe no site) |

`/rodar` só é chamada por dentro de `/dia`; `/teste-llm` só aparece nos testes.
Testes: `tests/test_pre_dado.py`, `test_revisao_na_rua.py`, `test_pos_dado.py`, `test_hoje.py`,
`test_rotas.py` e `test_salas.py`. Exemplos de curl: `README.md` da raiz.
