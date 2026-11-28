"""RAG (busca em documentos para o LLM citar): corte em trechos, embeddings, armazém de vetores e busca híbrida.

    uv run python -m app.rag.ingest ../../docs     # indexa uma pasta (md, txt, pdf, csv)
    hits = await hybrid_search("horário da coleta", k=5)

Módulos:
- chunk.py   trechos estruturais (texto literal + metadados + texto de embedding)
- embed.py   embeddings via app.llm.embed_texts, com cache pelo hash do conteúdo
- store.py   protocolo VectorStore: MemoryStore (numpy, salvo em disco) e PgVectorStore
             (Postgres com a extensão pgvector)
- bm25.py    tokenizador + Okapi BM25 (ranking por palavras) em Python puro
- search.py  busca híbrida: vetores + BM25 + códigos exatos, fundidos por RRF
             (Reciprocal Rank Fusion, fusão pelas posições)
- ingest.py  CLI que lê uma pasta e preenche o armazém

Este pacote veio do template do hackathon. No Olho na Pista, quem chama a busca é só a
ferramenta search_docs do chat do template (app/tools/builtin.py). Esse chat é o do front
React do template (front/), que o deploy compila e app/main.py serve na rota coringa; a tela
/operador e o site (V1_Site/site/) não o usam. O deploy (deploy/Dockerfile) não roda a
ingestão e rag_index/ está no .gitignore: o servidor publicado só tem índice se alguém
rodar a ingestão à mão contra o Postgres dele (tabela rag_chunks).
"""
