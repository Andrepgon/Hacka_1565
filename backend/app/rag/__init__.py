"""RAG: chunking, embeddings, vector store and hybrid search.

    uv run python -m app.rag.ingest ../../docs     # index a folder (md, txt, pdf, csv)
    hits = await hybrid_search("horário da coleta", k=5)

Modules:
- chunk.py   structural chunks (literal text + metadata + embedding text)
- embed.py   embeddings through app.llm.embed_texts, cached by content hash
- store.py   VectorStore protocol: MemoryStore (numpy, saved to disk) and PgVectorStore
- bm25.py    tokenizer + Okapi BM25 in pure Python
- search.py  hybrid search: vector + BM25 + exact codes, fused with RRF
- ingest.py  CLI that reads a folder and fills the store
"""
