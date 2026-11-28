# backend/app/ — código do backend

Pacote Python servido pelo FastAPI. Aqui estão as quatro frentes do produto (ônibus -> pré-dado -> tabela
`ocorrencias` -> pós-dado -> 1746 SIMULADO -> verificação pelos ônibus; rotas das equipes), o núcleo
compartilhado (app, configuração, porta única do LLM, protocolos) e o chat herdado do template.

| Arquivo | O que faz |
|---|---|
| `main.py` | `create_app()`: monta `/api/*`, `/health`, `/api/config`, as telas (`/` -> `/boas-vindas`, `/hoje`, `/chamados` e `/operador`, `/rotas`), as salas por visitante e o boot degradado (cai para memória se o banco falhar). |
| `salas.py` | Uma demonstração privada por navegador (cookie `olho_sala`), em memória; curl e testes sem cookie usam o estado compartilhado. `SALAS_POR_VISITANTE=0` desliga. |
| `settings.py` | Configuração por variável de ambiente e `.env`; todo campo tem padrão. Parte dos campos só serve ao chat do template. |
| `llm.py` | `call_model`: única porta para o LLM (cascata de modelos por papel, saída validada, custo). Usado pela visão, pelo julgamento e pelas rotas. |
| `protocolos.py` | Órgão, serviço oficial e prazo de cada rótulo, lidos de `data/protocolos_prefeitura.csv`. É regra: o LLM nunca escolhe o órgão. |
| `cost.py` + `prices.yaml` | Preço por modelo (USD por 1M de tokens) usado em todo `call_model`; o teto por turno (`CostLedger`) só o chat usa. |
| `fake_llm.py` | Modelo falso para testes (roteiro `FakeScript`) e para `LLM_FAKE=1` (heurística que só atende o chat). |
| `services.py` | Objeto `Services` em `app.state.services`; o produto usa só `settings` e `http`. |
| [`pre_dado/`](pre_dado/README.md) | Sensores do ônibus SIMULADO -> detectores -> agente de percepção -> `ocorrencias`. |
| [`pos_dado/`](pos_dado/README.md) | Agente de julgamento, chamados no 1746 SIMULADO, operador e verificação pelos ônibus. |
| [`rotas/`](rotas/README.md) | Agente de rotas: a rota do dia de cada equipe (SIMULADO). |
| [`api/`](api/README.md) | Roteadores HTTP sob `/api`. |
| [`static/`](static/README.md) | Telas `/boas-vindas` e `/hoje` (HTML puro). |
| `__init__.py` | Marca o pacote. |

## Herdado do template `hackathon-base`, sem tela do produto

| Arquivo | O que faz |
|---|---|
| [`agent/`](agent/README.md), [`tools/`](tools/README.md), [`rag/`](rag/README.md) | Chat LangGraph, ferramentas e RAG do template. |
| `store.py` | Chats do template (memória, SQLite ou Postgres). Cria `app_chats`, `app_messages` e `app_records` no boot e é o que o `/health` confere. |
| `memory.py` | Corte do histórico e resumo do chat. Só `estimate_tokens` serve ao produto (`llm.py` estima o custo com ele). |
| `guardrails.py` | Cerca `<dados>`, trava de escopo e conferência de citações do chat. Os agentes do produto montam a cerca à mão. |
| `events.py`, `sse.py` | Eventos SSE e o envio deles, usados só por `api/chat.py`. |

Testes: `backend/tests/` ([README](../tests/README.md)). Regras de LLM e órgão: `AGENTS.md`, regra 2.
