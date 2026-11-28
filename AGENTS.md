# AGENTS.md — Olho na Pista

Produto do Builders Day Rio (28/11/2026). A frota de ônibus percebe problemas da rua (buraco,
alagamento, lixo, árvore caída, semáforo apagado) e o sistema entrega isso à Prefeitura do Rio.

## Duas frentes, uma fronteira

- **Pré-dado** (`backend/app/pre_dado/`): sensores do ônibus → detectores sem LLM → agente de
  percepção → uma linha por problema na tabela `ocorrencias` (Postgres + PostGIS).
- **Pós-dado** (`backend/app/pos_dado/`): agente de julgamento (LLM + ferramentas + travas no código) lê
  `ocorrencias`, abre chamados no 1746 SIMULADO, manda a evidência intermediária para o operador e fecha ou
  reabre o chamado pela verificação dos ônibus. No pré-dado, escreve só `chamado_id`, `protocolo_1746`
  (`vincular_chamado`) e `status = em_verificacao`. Tela: `/operador`. Estado: `Olho na Pista/Pós-dado/`.
- Contrato da linha: `Olho na Pista/Arquitetura/Tabela ocorrencias (contrato pré → pós).md`.
  Evidências: `Olho na Pista/Pré-dado/Tabelas de evidência (capturas e eventos_sinal).md`.
- Glossário: `Olho na Pista/CONTEXT.md`. Esquemática: `Olho na Pista/Pré-dado/00 - Nascimento do dado.md`.

## Regras

1. `docs/CONTRATO.md` manda (stack, eventos SSE, contrato de ferramenta).
2. O LLM infere, o código decide. Toda chamada a LLM passa por `app.llm.call_model`.
3. Tudo o que vem do simulador leva `simulado = true` e aparece com o selo SIMULADO.
   O gabarito (`backend/data/sim/mundo_padrao.json`) só é lido pelo simulador e pelo placar.
4. O pré-dado só grava subtipos da lista fechada (`app/pre_dado/catalogo.py`). Nada sobre pessoas ou placas.
5. Testes sem rede e sem chave. Nunca abra nem imprima `.env`.
6. Coluna do contrato mudou: altere `pre_dado/models.py`, `pre_dado/db/postgres.py` e `db/schema.sql` juntos.

## Rodar

```bash
cd backend && uv sync && uv run pytest -q && uv run ruff check .
uv run python -m app.pre_dado.cli --dias 3          # simula 3 dias no terminal
LLM_FAKE=1 uv run uvicorn app.main:app --port 8000  # API em /api/pre-dado/*
```

Padrões e receitas: base `hackathon-base` (abra o Claude Code com `--add-dir` nela).
Trabalho em paralelo: `Olho na Pista/Pré-dado/Fluxo de trabalho com worktrees.md`.
