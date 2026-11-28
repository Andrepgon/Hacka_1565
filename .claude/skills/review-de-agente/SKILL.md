---
name: review-de-agente
description: Use antes de cada merge na main, ou quando pedirem para revisar código de agente - diffs que tocam app/agent, app/tools, app/llm.py, app/rag, app/guardrails.py, prompts ou eventos SSE. Procura laço sem teto, saída do LLM usada sem validar, escrita sem confirm, erro de ferramenta engolido, injeção por dado de fora, custo sem teto, segredo em log. Revisa, não corrige.
---

# Revisão de código de agente

Checklist completo: `conhecimento/processo-com-agentes-de-codigo.md`, seção 13
("Checklist genérico para código de agente"). Contrato: `docs/CONTRATO.md` (ou `templates/CONTRATO.md`).

## Passos

1. Leia `AGENTS.md`/`CLAUDE.md` e o contrato. Pegue o diff: `git diff main...HEAD` (ou o alvo
   que o usuário indicar) e `git diff --stat`.
2. Rode `cd backend && uv run pytest -q` e, se o front mudou, `cd front && pnpm test --run && pnpm typecheck`.
3. Passe o checklist da seção 13 nos arquivos tocados. Compare com o código canônico dos templates:
   - laço: `run_agent_loop` em `app/agent/loop.py` (teto `agent_max_rounds`, última rodada `tool_choice="none"`);
   - decisão: `validate_decision` em `app/agent/router.py` e `route()` em `app/agent/graph.py`;
   - escrita: só em `app/agent/commit.py`, chamada pelo nó `confirm`;
   - ferramenta: `run_tool` em `app/tools/registry.py` (valida args, corta em `TOOL_TIMEOUT_S`,
     erro vira `status="error"`; só `BudgetExceeded` sobe e vira `refusal` `budget`);
   - botões: o cliente só força `BUTTON_ACTIONS` (`app/agent/actions.py`, igual ao `ButtonAction`
     de `app/api/chat.py` e de `front/src/api/client.ts`); ação que precisa de argumento do
     roteador não entra ali;
   - limites: até 3 sugestões e até 4 opções por pergunta (`MAX_SUGGESTIONS`/`MAX_OPTIONS` em
     `router.py`, iguais no front e nos canais);
   - LLM: só `call_model`/`embed_texts` de `app/llm.py` (o `tests/test_static_guards.py` confere
     com `ast` que nenhum outro módulo importa SDK de provedor; confira que continua passando);
   - dado de fora: `fence()` e `FENCE_RULE` de `app/guardrails.py`; citações por `check_citations`;
   - eventos novos: espelhados em `app/events.py` e `front/src/api/events.ts`, e no contrato.
4. Procure também: prompt alterado sem subir `PROMPT_VERSION`; ação nova sem caso no golden set
   do roteador (`tests/golden/router_cases.yaml`, se o produto já criou);
   chamada externa sem `timeout`; `except Exception: pass`; IO síncrona no event loop;
   valor de `.env` ou PII em log/evento; log com conteúdo da mensagem ou da resposta (o padrão é
   ids, tipos, contagens e a `ref` do erro); `str(exc)` do provedor indo para o usuário (a
   mensagem de `error`/`refusal` é sempre fixa); nó que muta `state` em vez de devolver `dict`.

## Saída

```
## Revisão de <branch>
### Crítico      (quebra a demo, escreve sem confirmar, vaza segredo, laço sem teto)
### Melhoria     (robustez, custo, teste faltando)
### Sugestão     (legibilidade, consistência)
### Positivos
```

Cada achado: `arquivo:linha`, o problema em uma frase, o cenário que falha e a correção sugerida.
Não edite arquivos e não faça commit: a correção vira lista de trabalho para outra sessão.
