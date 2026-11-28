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

## Estado em 28/11, 14h (leia antes de mexer)

- **Deploys:** Railway (backend + `/operador`) e Vercel (site, pasta `V1_Site/site/`) publicam a partir da `main`
  sozinhos. Cada push vai para produção: rode os testes antes.
- **Agentes implementados:** percepção (pré-dado) e julgamento + verificação pelos ônibus (pós-dado). Planejador e
  Roteirizador do cofre **não existem no código**.
- **Cada navegador tem a sua demonstração** (`backend/app/salas.py`, cookie `olho_sala`): o que um visitante faz
  não aparece para outro. A sala fica em memória e um redeploy apaga. `curl` e scripts sem o cookie usam o
  estado compartilhado (Postgres). `SALAS_POR_VISITANTE=0` no Railway desliga e todos voltam ao estado único.
- **Site:** um dono só (André). Fonte única `V1_Site/site/`.
- **Registro do que foi feito e por quê:** `Olho na Pista/Hackathon/Registro do João (pós-dado, pesquisa e repo).md`.
- **Para quem avalia:** o topo do `README.md` liga cada critério à evidência.

## Regras

1. Contratos: a linha de `ocorrencias` segue `Olho na Pista/Arquitetura/Tabela ocorrencias (contrato pré → pós).md`;
   as rotas, `docs/contrato-rotas.md`; `call_model`, ferramentas e eventos SSE herdados da base, `docs/CONTRATO.md`.
2. O LLM infere, o código decide. Toda chamada a LLM passa por `app.llm.call_model`.
   **Órgão, serviço e prazo são regra:** sempre `app.protocolos` (tabela `backend/data/protocolos_prefeitura.csv`,
   com a fonte oficial em cada linha). Nunca deixe o LLM escolher o órgão.
3. Tudo o que vem do simulador leva `simulado = true` e aparece com o selo SIMULADO.
   O gabarito (`backend/data/sim/mundo_padrao.json`) só é lido pelo simulador e pelo placar.
4. O pré-dado só grava subtipos da lista fechada (`app/pre_dado/catalogo.py`). Nada sobre pessoas ou placas.
5. Testes sem rede e sem chave. Nunca abra nem imprima `.env`.
6. Coluna do contrato mudou: altere `pre_dado/models.py`, `pre_dado/db/postgres.py` e `db/schema.sql` juntos.
7. **Documentação faz parte do código.** Todo código novo ou alterado entra documentado, em português:
   - Python: docstring no estilo Google em toda função, classe e módulo. Primeira frase diz o que a função faz
     para quem chama; `Args` explica significado, unidade e formato (o tipo já está na assinatura); `Returns`
     ou `Yields` explica o resultado, inclusive `None` e lista vazia; `Raises` só para exceções que chegam a
     quem chama. Sem seções vazias. Função de teste: uma frase dizendo o que o teste garante.
   - JavaScript (inclusive o `<script>` das telas HTML): JSDoc curto nas funções com `@param`/`@returns` quando
     o significado não é óbvio pelo nome.
   - Comentário explica o **porquê** (regra de negócio, limite, fonte oficial), nunca repete a linha seguinte
     nem conta a conversa com a IA. Número mágico ganha o motivo ao lado.
   - Pasta nova ganha um `README.md` curto: para que serve, o que tem em cada arquivo, quem usa.
   Para revisar um commit nessa régua, use a skill `revisar-documentacao-commit`.

## Rodar

```bash
cd backend && uv sync && uv run pytest -q && uv run ruff check .
uv run python -m app.pre_dado.cli --dias 3          # simula 3 dias no terminal
LLM_FAKE=1 uv run uvicorn app.main:app --port 8000  # API em /api/pre-dado/* e /api/pos-dado/*; tela em /operador
```

Padrões e receitas: base `hackathon-base` (abra o Claude Code com `--add-dir` nela).
Trabalho em paralelo: `Olho na Pista/Pré-dado/Fluxo de trabalho com worktrees.md`.
