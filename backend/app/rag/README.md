# backend/app/rag/

> **Herdado do template `hackathon-base`: nenhuma tela do produto usa esta pasta.**

Busca em documentos (RAG) do chat do template.

| Arquivo | O que faz |
|---|---|
| `ingest.py` | Linha de comando que indexa documentos. |
| `chunk.py` | Divide documentos em trechos. |
| `embed.py` | Gera embeddings. |
| `store.py`, `schema.sql` | Índice local ou pgvector. |
| `bm25.py`, `search.py` | Busca por palavras e busca híbrida. |
| `config.py` | Configuração. |
