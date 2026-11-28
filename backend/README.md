# Backend (FastAPI + LangGraph + OpenAI)

Backend de agente pronto para copiar: chat com streaming SSE, roteador com lista fechada de ações,
loop de ferramentas com fontes `[n]`, proposta com confirmação, custo por turno e LLM falso para
rodar sem chave. O contrato (eventos, variáveis, pastas) está em `../CONTRATO.md`.

## Rodar

```bash
uv sync
LLM_FAKE=1 uv run uvicorn app.main:app --reload     # sem chave: respostas de demonstração
uv run uvicorn app.main:app --reload                # com OPENAI_API_KEY no ambiente ou no .env
```

No PowerShell: `$env:LLM_FAKE="1"; uv run uvicorn app.main:app --reload`.

`app.main:app` é o app criado no import (`app = create_app()` no fim de `main.py`); é o alvo
local e o do `deploy/Dockerfile`. `uvicorn app.main:create_app --factory` também funciona
(monta um app novo); os testes chamam `create_app()` com settings próprios.

Onde fica o `.env`: o backend lê `../.env` (um nível acima de `backend/`, ou seja, a raiz do
produto) e depois `backend/.env`; o segundo ganha, chave a chave, e o ambiente do processo ganha
dos dois. **Dentro desta base, `../.env` é `templates/.env`**: o `.env` da raiz da base não é lido.
As `RAG_*` seguem a mesma regra. Teste rápido:

```bash
curl -s localhost:8000/health
curl -N -X POST localhost:8000/api/chat -H "Content-Type: application/json" \
  -d '{"message":"oi","client_message_id":"m1"}'
```

Se `../front/dist` existir (`pnpm build` no front), o backend serve a SPA em `/`.

## Testes

```bash
uv run pytest -q
uv run ruff check .
uv run pytest -q -c pyproject.toml -p no:cacheprovider ../canais/whatsapp/tests   # router do WhatsApp
```

Sem rede (o `conftest.py` bloqueia sockets fora do loopback) e sem chave (LLM falso roteirizado).
Num teste, roteirize as respostas por papel:

```python
async def test_algo(make_client):
    client, script = make_client(agent_max_rounds=3)          # overrides de Settings
    script.push("router", {"reason": "...", "action": "agent"})
    script.push("answer", {"tool_calls": [{"name": "search_docs", "args": {"query": "x"}}]},
                "Resposta com fonte [1].")
    events = await post_chat(client, message="pergunta")
    assert script.calls_for("answer")[0].kwargs["tools"]      # o que chegou ao modelo
```

Itens do roteiro: texto, `dict` (vira JSON da saída estruturada), `{"tool_calls": [...]}`,
uma exceção (testa cascata e evento `error`) ou um `callable(messages, kwargs)`.
Fila vazia → heurística do modo demonstração. O roteiro só existe dentro do processo (testes):
com `LLM_FAKE=1` no servidor, quem responde é sempre a heurística.

Testes de guarda que já vêm: `tests/test_static_guards.py` (só `app/llm.py` importa `openai` /
`langchain_openai`), `tests/test_logs_and_errors.py` (log sem conteúdo, erro do provedor nunca
chega ao usuário, orçamento estourado dentro de ferramenta vira `refusal`) e
`tests/test_forced_action.py` (só `confirm`/`cancel` podem ser forçados).

## Como o turno funciona

```
POST /api/chat → run_turn (agent/turn.py)
  turn.start → [trava por chat, idempotência por client_message_id]
  grafo: scope → understand → answer | agent | clarify | propose | confirm | cancel
  cost → done (o relay em sse.py garante `done` no fim, inclusive depois de `error`)
```

| Arquivo | O que faz |
|---|---|
| `app/llm.py` | `call_model(role, messages, schema=, tools=, on_delta=, ledger=)`: único ponto de chamada a LLM. Cascata por papel (`MODEL_ROUTER`, `MODEL_ANSWER`, `MODEL_EMBEDDINGS`, `MODEL_WEB_SEARCH`) com fallback em ordem (o próximo modelo só entra se o anterior falhou antes de mandar texto), saída estruturada validada em código, streaming, custo. `embed_texts()` para embeddings. |
| `app/fake_llm.py` | Modelo falso (LangChain `BaseChatModel`): roteiro nos testes, heurística no `LLM_FAKE=1`. |
| `app/cost.py` + `prices.yaml` | Micro-USD inteiros; teto por turno (`TURN_BUDGET_USD`) conferido **antes** de cada chamada. |
| `app/guardrails.py` | Trava de escopo (`APP_SCOPE`, falha fechada), cerca `<dados>`, conferência de citações. |
| `app/memory.py` | Corte do histórico por tokens (fixa a última pergunta) + resumo incremental. |
| `app/store.py` | Chats: `MemoryStore` (padrão), `SQLiteStore` (`SQLITE_PATH`), `PostgresStore` (`DATABASE_URL`). |
| `app/services.py` | `Services`: settings, llm, store, http, grafo e uma trava por chat (`chat_busy`). |
| `app/agent/` | `actions.py` (lista fechada, `BUTTON_ACTIONS`), `router.py` (`Decision`, `validate_decision`), `graph.py`, `loop.py`, `turn.py`, `commit.py`, `state.py` (`TurnState`, `TurnDeps`), `prompts/*.md`. |
| `app/tools/` | `base.py` (`ToolResult`, `Citation`, `ToolContext`), `registry.py` (`@tool`, `run_tool` com timeout), `builtin.py`. |
| `app/rag/` | `ingest.py` (CLI), `search.py` (`hybrid_search`), `store.py` (`MemoryStore` de **vetores** ou `PgVectorStore`), `bm25.py`, `chunk.py`, `embed.py`, `config.py`, `schema.sql`. |

Atenção ao nome: há dois `MemoryStore`. O de `app/store.py` guarda chats; o de `app/rag/store.py`
guarda os vetores do RAG.

Regras que o código segue: o LLM infere e o código decide (ação inválida vira `clarify`);
escrita fora do chat só depois de `confirm`; botões da UI mandam `action` e pulam o roteador.
Só `confirm` e `cancel` (`BUTTON_ACTIONS`) podem ser forçados: outro valor em `action` volta 422.
Limites: até 3 sugestões (`MAX_SUGGESTIONS`) e até 4 opções por pergunta (`MAX_OPTIONS`), em `router.py`.

## Adicionar uma ferramenta

Exemplo (`protocol_status` não vem no template; é o modelo para copiar). Em `app/tools/builtin.py`
(ou num módulo novo importado em `main.py`):

```python
class ProtocolArgs(BaseModel):
    number: str = Field(description="Número do protocolo, só dígitos.")

@tool(description="Consulta o andamento de um protocolo. Use quando o usuário informar um número.")
async def protocol_status(args: ProtocolArgs, ctx: ToolContext) -> ToolResult:
    resp = await ctx.http.get("https://api.exemplo.org/protocolos/" + args.number)
    data = resp.json()
    return ToolResult(
        for_model=f"Status: {data['status']}",                       # o que o modelo lê
        display={"table": {"columns": ["Número", "Status"],           # vira tool.display
                           "rows": [[args.number, data["status"]]]}},
        citations=[Citation(title="Sistema de protocolos", snippet=data["status"], kind="tool")],
    )
```

A descrição e os campos **são o prompt** da ferramenta. O schema vai em modo estrito da OpenAI
(`openai_strict_schema` em `llm.py`; o teste `test_all_schemas_are_openai_strict` pega schema
incompatível). Campos opcionais chegam como `null` e o registry aplica o default do pydantic.
`run_tool` corta a ferramenta em `TOOL_TIMEOUT_S` (padrão 30 s) e devolve `status="error"`;
exceção também vira `status="error"`, menos `BudgetExceeded`, que encerra o turno.

## Adicionar uma ação

1. `app/agent/actions.py`: nome + descrição de uma linha (vai para o prompt do roteador).
2. `app/agent/graph.py`: nó com o **mesmo nome** em `ACTION_NODES` (um `assert` confere).
3. Se a ação precisa de argumento, um campo opcional em `router.Decision` e a validação em
   `validate_decision`.
4. Se for liberada só em certo estado, filtre em `allowed_actions`.
5. Só se um botão precisar forçá-la: acrescente em `BUTTON_ACTIONS` (`actions.py`), em `ButtonAction`
   (`app/api/chat.py`, um `assert` confere os dois) e em `ButtonAction` do front (`src/api/client.ts`).
   O nó tem de funcionar sem os argumentos do roteador, porque a ação forçada não passa por ele.
6. Teste com o roteiro: `script.push("router", {"reason": "...", "action": "nova"})`.

Ações que mudam algo fora do chat devem passar por `propose` → `confirm`; o que o `confirm`
executa fica em `app/agent/commit.py` (`COMMIT_HANDLERS` por `kind`).

## Prompts

`app/agent/prompts/*.md` com `{{placeholders}}`. Mudou um prompt, aumente `PROMPT_VERSION`
em `prompts/__init__.py`: a versão é salva no `meta` de cada resposta.

## Variáveis opcionais

Todas têm padrão e estão na tabela "Variáveis opcionais" do `../CONTRATO.md` (e comentadas no
`.env.example`): `SQLITE_PATH`, `MODEL_WEB_SEARCH` (padrão = `MODEL_ROUTER`), `AGENT_MAX_ROUNDS` (5),
`TOOL_TIMEOUT_S` (30), `HISTORY_MAX_TOKENS` (12000), `ESTIMATE_OUTPUT_TOKENS` (1500),
`LLM_TIMEOUT_S` (60), `FRONT_DIST` e as do RAG (`RAG_INDEX_DIR`, `RAG_CACHE_PATH`,
`RAG_CHUNK_CHARS`, `RAG_OVERLAP_CHARS`, `RAG_MIN_SIMILARITY`, `RAG_POOL`).

## Armadilhas conhecidas

- Preços em `prices.yaml` são de referência: confira antes do evento. Modelo sem preço usa `default`
  (conservador) e gera um aviso no log.
- No modo agente o texto final sai depois da conferência de citações (em pedaços de ~32 caracteres),
  não token a token. Só o nó `answer` faz streaming de verdade.
- Na última rodada do loop, as ferramentas continuam na chamada com `tool_choice="none"`. As chamadas
  de ferramenta de uma rodada rodam em sequência, sem dedupe.
- Logs: ids, tipos, contagens e `ref` (com stack trace); nunca o texto do usuário ou da resposta.
  O usuário vê só mensagens fixas em pt-BR (ver "Vocabulário de `reason`" no contrato).
- A trava por chat é por processo: com mais de uma réplica, use uma trava no banco.
- `PostgresStore` abre uma conexão por consulta (simples e compatível com o pooler); com
  tráfego, troque por `psycopg_pool`.
