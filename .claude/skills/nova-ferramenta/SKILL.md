---
name: nova-ferramenta
description: Use quando o agente do produto precisar de uma capacidade nova - consultar uma API, ler um CSV/JSON, calcular algo, mostrar pontos no mapa - ou quando pedirem "cria uma ferramenta/tool". Cria a ferramenta seguindo o contrato (ToolResult, @tool, schema estrito), registra no boot e escreve o teste sem rede.
---

# Nova ferramenta

Receita: `receitas/nova-ferramenta.md`. Padrões: `conhecimento/ferramentas.md`.
Contrato: seção "Contrato de ferramenta" de `templates/CONTRATO.md`.

## Antes de escrever

- É escrita fora do chat (abrir, enviar, salvar)? **Não é ferramenta:** use `propose` → `confirm`
  (`receitas/aprovacao-humana.md`).
- São perguntas com números sobre uma tabela? Use `receitas/text2sql-seguro.md`.
- Confirme com o usuário: fonte dos dados (URL da API ou arquivo), campos de entrada, o que a
  UI deve mostrar (`title`, `table`, `cards`, `points`).

## Passos

1. Crie `backend/app/tools/<nome>.py` (arquivo novo seu; no template só existem as embutidas de
   `builtin.py`) copiando a estrutura de `protocol_status` da receita:
   - `class <Nome>Args(BaseModel)` com `Field(description=...)` em todo campo (é o prompt).
   - `@tool(description="O que faz. Quando usar. O que volta.")` numa `async def`.
   - HTTP por `ctx.http` com `timeout=`; segredo por `ctx.settings`, nunca pelo modelo.
   - Volte `ToolResult(for_model=..., display=..., citations=[Citation(title=..., snippet=..., kind="tool")])`
     (`snippet` é obrigatório no `Citation`).
     Nada encontrado → `status="empty"`; entrada ruim → `ToolResult.error("... o que o modelo deve fazer")`.
   - Texto livre de fora em `for_model` vai com `fence()` de `app.guardrails`.
   - Não engula exceções: o `run_tool` já transforma em `status="error"` (e corta a chamada em
     `TOOL_TIMEOUT_S`, padrão 30 s). Só `BudgetExceeded` sobe e encerra o turno com `refusal` `budget`.
   - O `ToolContext` traz `chat_id`, `settings`, `http`, `ledger` e `extras` (um `dict` vazio: o
     `run_agent_loop` não preenche; se precisar de uma dependência sua ali, passe em `loop.py`).
2. Registre em `backend/app/main.py`: `from app.tools import <nome> as _<nome>  # noqa: F401`.
3. Teste em `backend/tests/test_<nome>.py`: `httpx.MockTransport` para a API, um caso ok, um
   `empty`, um `error`, e um de ponta a ponta com `make_client` + `script.push("router", decision("agent"))`
   + `script.push("answer", {"tool_calls": [...]}, "texto com [1]")`, trocando
   `client.app.state.services.http` pelo cliente com mock.
4. Rode `cd backend && uv run pytest -q`. O `test_all_schemas_are_openai_strict` precisa passar.
5. Se a ferramenta usa uma chave nova de `display`, avise que o front mostra em "Dados brutos"
   até criar o componente (`templates/front/README.md`, "Como acrescentar um tipo de display").

## Ao terminar, mostre

O arquivo criado, a linha do `main.py`, o resultado do `pytest` e uma pergunta de exemplo para
testar com a chave real (o `LLM_FAKE=1` não chama ferramentas novas).
