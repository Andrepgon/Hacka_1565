-- RAG chunks in Postgres + pgvector. Applied by PgVectorStore.init() (idempotent).
-- On Supabase, pgvector is available; if CREATE EXTENSION fails, enable "vector"
-- in Database > Extensions and run again.
-- vector(1536) matches text-embedding-3-small. Another model = change it here
-- and PG_DIMS in store.py, then re-ingest. HNSW supports up to 2000 dims.

CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS rag_chunks (
    chunk_id        text PRIMARY KEY,
    doc_id          text NOT NULL,
    source          text NOT NULL,
    title           text NOT NULL,
    section         text NOT NULL DEFAULT '',
    page            integer,
    part            integer NOT NULL DEFAULT 1,
    parts           integer NOT NULL DEFAULT 1,
    url             text,
    text            text NOT NULL,
    metadata        jsonb NOT NULL DEFAULT '{}'::jsonb,
    embedding_text  text NOT NULL,
    embedding_model text NOT NULL,
    embedding       vector(1536) NOT NULL,
    tsv             tsvector GENERATED ALWAYS AS (
                        to_tsvector('portuguese', title || ' ' || section || ' ' || text)
                    ) STORED,
    created_at      timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS rag_chunks_doc_idx ON rag_chunks (doc_id);
CREATE INDEX IF NOT EXISTS rag_chunks_embedding_hnsw
    ON rag_chunks USING hnsw (embedding vector_cosine_ops);
CREATE INDEX IF NOT EXISTS rag_chunks_tsv_idx ON rag_chunks USING gin (tsv);
