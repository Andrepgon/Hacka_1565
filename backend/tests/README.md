# backend/tests/

Testes sem rede e sem chave: `cd backend && uv run pytest -q`. `conftest.py` traz as fixtures comuns.

| Grupo | Arquivos (`test_*.py`) |
|---|---|
| Produto | pre_dado, pos_dado, rotas, protocolos, revisao_na_rua, salas, hoje, boas_vindas |
| Infraestrutura | boot, llm, cost, offline_guard, static_guards, logs_and_errors |
| Chat herdado do template | agent_loop, router, sse, forced_action, idempotency, guardrails, memory_store, rag, tools |
