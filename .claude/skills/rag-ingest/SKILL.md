---
name: rag-ingest
description: Use quando pedirem para carregar, indexar ou ingerir documentos (normas, guias, FAQs, PDFs, planilhas) para o agente responder com citações, ou para testar se a busca nos documentos está achando a coisa certa. Roda o ingest do RAG (índice local ou pgvector no Supabase) e testa a busca e o chat.
---

# RAG: ingerir uma pasta e testar a busca

Receita: `receitas/rag-com-pgvector.md`. Padrões: `conhecimento/rag.md`.
Código: `backend/app/rag/` (`ingest.py`, `search.py`, `store.py`, `schema.sql`).

## Passos

1. Confirme a pasta dos documentos (padrão `documentos/` na raiz do produto). Liste os arquivos
   e os formatos: `.md .markdown .txt .pdf .csv` entram; outros são ignorados. Avise se houver
   PDF escaneado (sem texto) ou arquivo enorme.
2. Descubra o destino sem abrir o `.env`: `python scripts/check-env.py --offline` mostra se
   `DATABASE_URL` e `OPENAI_API_KEY` existem.
   - Sem `DATABASE_URL`: índice local em `backend/rag_index/`.
   - Com `DATABASE_URL`: tabela `rag_chunks` no Postgres; exige chave real (vetores de 1536 dims).
3. Ingest:
   - Teste do fluxo sem custo: `cd backend && LLM_FAKE=1 uv run python -m app.rag.ingest ../documentos`.
   - Vetores reais (pede o ok do usuário, tem custo de embeddings):
     `cd backend && uv run python -m app.rag.ingest ../documentos` (`--reset` para recomeçar).
   - Leia o relatório: arquivos, trechos, pulados e motivo.
4. Teste a busca com 3 a 5 perguntas reais do domínio, com o snippet `hybrid_search` da receita
   (passo 3), usando o mesmo modo (`LLM_FAKE` ou não) do ingest. Mostre título, `score` e
   `channels` de cada resultado e diga se a seção certa veio no topo.
5. Teste no chat: servidor no ar, uma pergunta dos documentos; confira passo
   "Ferramenta: search_docs", cards e fonte `[n]` certa.
6. Se não achar: verifique títulos (`#`) no Markdown, `RAG_MIN_SIMILARITY` (padrão 0.2), e se o
   índice foi feito com outro modelo (a busca cai para só léxico). Proponha 3 casos com `cites:`
   para o golden set do produto, `backend/eval/questions.yaml` (não vem no template: é criado pela
   parte 2 de `receitas/golden-set-de-avaliacao.md`).

## Cuidados

- Os `RAG_*` (`RAG_MIN_SIMILARITY`, `RAG_INDEX_DIR`...) vêm do ambiente e também do `.env` da raiz
  e do `backend/.env`; o `.env` é lido uma vez por processo, então reinicie o servidor depois de
  mudar. Não abra o `.env` para conferir: use `python scripts/check-env.py --offline`.
- Índice local precisa ir no commit (`backend/rag_index/`) para chegar ao deploy.
- Não imprima conteúdo inteiro de documentos sensíveis no chat; mostre títulos e trechos curtos.
