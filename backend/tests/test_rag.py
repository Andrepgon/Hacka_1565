"""Testa o RAG (busca nos documentos) do chat do template sem rede: embeddings determinísticos por hash entram em todo lugar."""

import hashlib
import json
import re

import httpx
import numpy as np
import pytest

from app.rag import search as search_mod
from app.rag.bm25 import BM25, fold, tokenize
from app.rag.chunk import chunk_csv, chunk_markdown, chunk_pages, pack, split_markdown_sections
from app.rag.embed import Embedder, EmbeddingCache
from app.rag.ingest import ingest_folder
from app.rag.search import extract_codes, hybrid_search, rrf
from app.rag.store import MemoryStore
from app.tools.base import ToolContext
from app.tools.registry import run_tool
from conftest import decision, make_settings, post_chat, text_of

MODEL_KEY = "test-hash"


def hash_vector(text: str, dim: int = 128) -> list[float]:
    """Devolve um vetor falso: cada palavra (sem acento e sem stopword) soma 1 numa das ``dim`` posições, escolhida pelo hash SHA-256.

    Textos com palavras em comum dão vetores parecidos.
    """
    vec = [0.0] * dim
    for word in tokenize(text):
        vec[int(hashlib.sha256(word.encode()).hexdigest(), 16) % dim] += 1.0
    return vec


def fake_embedder(cache: EmbeddingCache | None = None) -> Embedder:
    """Devolve um Embedder com vetores por hash, chave de modelo MODEL_KEY e lotes de 2 textos."""

    async def embed_fn(texts: list[str]) -> list[list[float]]:
        """Devolve o vetor por hash de cada texto, na ordem."""
        return [hash_vector(t) for t in texts]

    return Embedder(embed_fn, model_key=MODEL_KEY, cache=cache, batch_size=2)


@pytest.fixture(autouse=True)
def reset_rag_defaults():
    """Depois de cada teste, tira o store e o embedder padrão que o teste tenha instalado na busca."""
    yield
    search_mod.set_store(None)
    search_mod.set_embedder(None)


GUIDE = """# Guia de Serviços

Texto de abertura do guia.

## Coleta de lixo

A coleta domiciliar passa às segundas, quartas e sextas.

### Coleta seletiva

Recicláveis vão no saco azul. Pedido pelo código COL-204.

## Iluminação pública

Poste apagado se registra pelo protocolo 1746 com o número do poste.

```
# isto não é título
```
"""


async def build_store(docs: dict[str, str]) -> MemoryStore:
    """Monta um MemoryStore com os documentos markdown dados (nome do arquivo -> texto), já com vetores por hash."""
    store, embedder = MemoryStore(), fake_embedder()
    for source, text in docs.items():
        chunks = chunk_markdown(text, source)
        await store.upsert(chunks, await embedder.embed([c.embedding_text for c in chunks]), MODEL_KEY)
    return store


# ---------------------------------------------------------------------------
# Chunking
# ---------------------------------------------------------------------------


def test_markdown_chunks_follow_headings():
    """Garante que os trechos do markdown seguem os títulos, ignoram "#" dentro de bloco de código, guardam o texto literal, ids estáveis e a url, e que o texto do embedding leva documento e seção."""
    chunks = chunk_markdown(GUIDE, "guia.md", url="https://example.org/guia")
    assert {c.title for c in chunks} == {"Guia de Serviços"}
    sections = [c.section for c in chunks]
    assert sections == [[], ["Coleta de lixo"], ["Coleta de lixo", "Coleta seletiva"], ["Iluminação pública"]]
    # Um '#' dentro de bloco de código não é título.
    assert "# isto não é título" in chunks[-1].text
    # Texto literal, ids determinísticos, url mantida.
    for c in chunks:
        for para in c.text.split("\n\n"):
            assert para in GUIDE
    assert [c.chunk_id for c in chunks] == [c.chunk_id for c in chunk_markdown(GUIDE, "guia.md")]
    assert chunks[0].url == "https://example.org/guia"
    emb = chunks[2].embedding_text
    assert emb.startswith("Documento: Guia de Serviços\nSeção: Coleta de lixo > Coleta seletiva")
    assert emb.endswith(chunks[2].text)
    assert chunks[2].display_title == "Guia de Serviços > Coleta seletiva"


def test_long_section_is_split_with_overlap():
    """Garante que uma seção longa vira partes numeradas de até 500 caracteres, cada uma começando com o fim da anterior."""
    paragraphs = [f"Parágrafo {i}. " + "palavra " * 30 for i in range(10)]
    text = "# Doc\n\n## Regras\n\n" + "\n\n".join(p.strip() for p in paragraphs)
    chunks = chunk_markdown(text, "regras.md", max_chars=500, overlap=80)
    assert len(chunks) > 2
    assert all(len(c.text) <= 500 for c in chunks)
    assert all(c.section == ["Regras"] and c.parts == len(chunks) for c in chunks)
    assert [c.part for c in chunks] == list(range(1, len(chunks) + 1))
    # Cada parte começa com o fim da anterior.
    for prev, cur in zip(chunks, chunks[1:]):
        head = cur.text.split("\n\n")[0]
        assert prev.text.endswith(head)
    assert "Parte 2 de" in chunks[1].embedding_text


def test_huge_paragraph_is_cut_at_sentence_or_word():
    """Garante que um parágrafo enorme é cortado no fim de frase sem perder texto, e que um texto sem espaço é cortado no tamanho exato."""
    sentence = "Esta frase tem um tamanho razoável para o teste. "
    parts = pack([sentence * 40], max_chars=300, overlap=0)
    assert all(len(p) <= 300 for p in parts)
    assert all(p.endswith(".") for p in parts[:-1])
    assert "".join(parts).replace(" ", "") == (sentence * 40).replace(" ", "")
    no_spaces = pack(["x" * 1000], max_chars=300, overlap=0)
    assert [len(p) for p in no_spaces] == [300, 300, 300, 100]


def test_sections_without_headings_and_empty_input():
    """Garante que texto sem título vira uma seção vazia com o nome do arquivo como título e que texto vazio não gera trecho."""
    assert split_markdown_sections("só um parágrafo") == [([], "só um parágrafo")]
    assert chunk_markdown("", "vazio.txt") == []
    chunks = chunk_markdown("linha um\n\nlinha dois", "notas.txt")
    assert chunks[0].title == "notas" and chunks[0].section == []


def test_csv_rows_become_chunks():
    """Garante que cada linha não vazia do CSV vira um trecho, com a 1ª coluna como seção, a coluna Link como url e o número da linha nos metadados."""
    text = "Nome;Descrição;Link\nColeta;Passa 3x por semana;https://example.org/c\n;;\nPoda;Sob pedido;\n"
    chunks = chunk_csv(text, "servicos.csv")
    assert len(chunks) == 2
    assert chunks[0].section == ["Coleta"] and chunks[0].url == "https://example.org/c"
    assert "Descrição: Passa 3x por semana" in chunks[0].text
    assert chunks[1].url is None and chunks[1].metadata == {"row": 3}


def test_pages_keep_page_numbers():
    """Garante que os trechos de páginas guardam o número da página (pulando página vazia) no título e no texto do embedding."""
    chunks = chunk_pages(["Página um texto.", "", "Página três texto."], "manual.pdf", title="Manual")
    assert [c.page for c in chunks] == [1, 3]
    assert chunks[1].display_title == "Manual (p. 3)"
    assert "Página: 3" in chunks[1].embedding_text


# ---------------------------------------------------------------------------
# BM25, códigos, RRF
# ---------------------------------------------------------------------------


def test_tokenize_folds_accents_and_drops_stopwords():
    """Garante que a tokenização tira acentos, põe em minúsculas e descarta stopwords."""
    assert fold("Iluminação") == "iluminacao"
    assert tokenize("Qual é o horário da coleta?") == ["horario", "coleta"]


def test_bm25_ranks_exact_terms():
    """Garante que o BM25 (busca por palavras) põe à frente quem repete mais o termo, ignora acentos e devolve vazio sem resultado ou sem documentos."""
    docs = ["coleta de lixo às segundas", "iluminação pública e postes", "coleta seletiva coleta azul"]
    bm25 = BM25(docs)
    top = bm25.top("coleta", 5)
    # Maior frequência do termo primeiro; o doc 1 não aparece.
    assert [i for i, _ in top] == [2, 0]
    # Não depende de acento.
    assert bm25.top("iluminacao", 5)[0][0] == 1
    assert bm25.top("inexistente", 5) == []
    assert BM25([]).top("x", 3) == []


def test_extract_codes():
    """Garante que extract_codes acha códigos com letra e número, protocolos com barra, números com ponto e números longos, e nada em texto comum."""
    assert extract_codes("status do COL-204 e do protocolo 2024/001?") == ["COL-204", "2024/001"]
    assert extract_codes("artigo 12.3 da norma A12") == ["12.3", "A12"]
    assert extract_codes("protocolo 1234567") == ["1234567"]
    assert extract_codes("sem código aqui") == []


def test_rrf_prefers_agreement():
    """Garante que a fusão RRF (Reciprocal Rank Fusion) põe à frente o que aparece em mais listas, dá 1/61 ao 1º lugar de uma lista e conta uma vez o repetido na mesma lista."""
    scores = rrf([["a", "b", "c"], ["c", "b"], ["b"]])
    order = sorted(scores, key=lambda x: -scores[x])
    assert order == ["b", "c", "a"]
    assert scores["a"] == pytest.approx(1 / 61)
    # Repetidos dentro de uma lista contam uma vez.
    assert rrf([["x", "x"]]) == {"x": pytest.approx(1 / 61)}


# ---------------------------------------------------------------------------
# Embedder + MemoryStore
# ---------------------------------------------------------------------------


async def test_embedder_batches_normalizes_and_caches(tmp_path):
    """Garante que o Embedder manda só textos únicos em lotes, normaliza os vetores, reaproveita o cache SQLite e separa o cache por modelo."""
    cache = EmbeddingCache(tmp_path / "cache.sqlite")
    emb = fake_embedder(cache)
    vecs = await emb.embed(["coleta de lixo", "poda de árvore", "coleta de lixo", "feira livre"])
    # 3 textos únicos, batch_size=2.
    assert emb.calls == 2
    assert all(abs(np.linalg.norm(v) - 1) < 1e-5 for v in vecs)
    assert np.allclose(vecs[0], vecs[2])

    again = fake_embedder(EmbeddingCache(tmp_path / "cache.sqlite"))
    await again.embed(["coleta de lixo", "feira livre"])
    # Tudo do cache SQLite.
    assert again.calls == 0

    other_model = Embedder(emb._embed_fn, model_key="another", cache=cache)
    await other_model.embed(["coleta de lixo"])
    # A chave do cache inclui o modelo.
    assert other_model.calls == 1


async def test_memory_store_vector_search_and_model_guard():
    """Garante que a busca por vetor acha a seção certa em ordem de similaridade, não compara vetores de outro modelo e recusa gravar com outro modelo."""
    store = await build_store({"guia.md": GUIDE})
    emb = fake_embedder()
    qvec = await emb.embed_one("poste apagado na rua")
    hits = await store.vector_search(qvec, 2, MODEL_KEY)
    assert hits[0][0].section == ["Iluminação pública"]
    assert hits[0][1] >= hits[1][1]
    assert await store.vector_search(qvec, 2, "other-model") == []
    with pytest.raises(ValueError):
        await store.upsert(chunk_markdown("x", "x.md"), [np.ones(3)], "other-model")


async def test_memory_store_save_load_and_refuse_broken(tmp_path):
    """Garante que o índice salvo volta igual (contagem, modelo, manifest) e que um manifest que não bate com os dados é recusado com ValueError."""
    store = await build_store({"guia.md": GUIDE})
    store.save(tmp_path / "idx")
    loaded = MemoryStore.load(tmp_path / "idx")
    assert await loaded.count() == await store.count()
    assert await loaded.model_key() == MODEL_KEY
    manifest = json.loads((tmp_path / "idx" / "manifest.json").read_text())
    assert manifest["n_docs"] == 1 and manifest["dims"] == 128

    manifest["n_chunks"] += 1
    (tmp_path / "idx" / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(ValueError):
        MemoryStore.load(tmp_path / "idx")


async def test_delete_doc_and_code_search():
    """Garante que a busca por código acha o código exato sem confundir com um código mais longo e que apagar um documento tira todos os trechos dele."""
    store = await build_store({"guia.md": GUIDE, "outro.md": "# Outro\n\nNada a ver, código COL-2040."})
    hits = await store.code_search(["col-204"], 5)
    # COL-2040 é outro código.
    assert [h[0].source for h in hits] == ["guia.md"]
    await store.delete_doc(hits[0][0].doc_id)
    assert {c.source for c in store._chunks.values()} == {"outro.md"}


# ---------------------------------------------------------------------------
# Busca híbrida
# ---------------------------------------------------------------------------


async def test_hybrid_search_contract_and_ranking():
    """Garante que a busca híbrida devolve os campos do contrato, acha a seção certa por vetor e por palavra e ordena por score."""
    store = await build_store({"guia.md": GUIDE})
    hits = await hybrid_search("onde registrar poste apagado?", k=2, store=store, embedder=fake_embedder())
    assert hits and hits[0]["section"] == "Iluminação pública"
    for key in ("title", "snippet", "text", "url", "score", "chunk_id"):
        assert key in hits[0]
    assert hits[0]["title"] == "Guia de Serviços > Iluminação pública"
    assert set(hits[0]["channels"]) >= {"vector", "lexical"}
    assert hits[0]["score"] >= hits[-1]["score"]


async def test_code_rescue_brings_the_exact_chunk():
    """Garante que, mesmo com similaridade mínima alta, o resgate por código traz o trecho com o código exato, e que sem resgate o canal code não aparece."""
    store = await build_store({"guia.md": GUIDE})
    hits = await hybrid_search("COL-204", k=3, store=store, embedder=fake_embedder(), min_similarity=0.99)
    assert hits[0]["section"] == "Coleta de lixo > Coleta seletiva"
    assert "code" in hits[0]["channels"]
    plain = await hybrid_search("COL-204", k=3, store=store, embedder=fake_embedder(),
                                min_similarity=0.99, rescue_codes=False)
    assert all("code" not in h["channels"] for h in plain)


async def test_search_degrades_to_lexical_when_embeddings_fail():
    """Garante que, se o embedding falha ou o índice é de outro modelo, a busca continua só por palavras."""

    async def broken(texts):
        """Sempre levanta RuntimeError, como um provedor fora do ar."""
        raise RuntimeError("provider down")

    store = await build_store({"guia.md": GUIDE})
    hits = await hybrid_search("coleta seletiva", k=3, store=store,
                               embedder=Embedder(broken, model_key=MODEL_KEY))
    assert hits and all(h["channels"] == ["lexical"] for h in hits)

    # Índice feito com outro modelo: os vetores não são comparados, a busca por palavras continua.
    other = await hybrid_search("coleta seletiva", k=3, store=store,
                                embedder=Embedder(fake_embedder()._embed_fn, model_key="other"))
    assert other and all("vector" not in h["channels"] for h in other)


async def test_empty_store_and_empty_query_return_nothing():
    """Garante que store vazio ou consulta só com espaços devolvem lista vazia sem calcular embedding."""
    calls = []

    async def spy(texts):
        """Registra os textos pedidos e devolve os vetores por hash."""
        calls.append(texts)
        return [hash_vector(t) for t in texts]

    emb = Embedder(spy, model_key=MODEL_KEY)
    assert await hybrid_search("qualquer", store=MemoryStore(), embedder=emb) == []
    assert await hybrid_search("   ", store=await build_store({"g.md": GUIDE}), embedder=emb) == []
    # Nenhum embedding pago à toa.
    assert calls == []


async def test_default_store_loads_saved_index_and_reloads(tmp_path, monkeypatch):
    """Garante que a busca sem store explícito lê o índice salvo em RAG_INDEX_DIR, devolve vazio sem índice e recarrega quando o manifest muda de data."""
    idx = tmp_path / "rag_index"
    monkeypatch.setenv("RAG_INDEX_DIR", str(idx))
    search_mod.set_embedder(fake_embedder())
    # Ainda não há índice.
    assert await hybrid_search("coleta") == []

    (await build_store({"guia.md": GUIDE})).save(idx)
    assert (await hybrid_search("coleta seletiva"))[0]["source"] == "guia.md"

    store = await build_store({"novo.md": "# Novo\n\nFeira livre aos sábados."})
    store.save(idx)
    import os
    stat = (idx / "manifest.json").stat()
    # Garante que a data de modificação mudou.
    os.utime(idx / "manifest.json", (stat.st_atime, stat.st_mtime + 5))
    assert (await hybrid_search("feira livre"))[0]["source"] == "novo.md"


# ---------------------------------------------------------------------------
# Ingest
# ---------------------------------------------------------------------------


def minimal_pdf(text: str) -> bytes:
    """Devolve os bytes de um PDF de uma página com ``text`` de verdade, o bastante para o pypdf extrair."""
    stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, obj in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + obj + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref)
    return bytes(out)


async def test_ingest_tiny_folder(tmp_path):
    """Garante que o ingest lê md, txt em subpasta, csv e pdf, pula o PDF quebrado e ignora docx, que reingerir substitui os trechos usando o cache e que reset deixa só a pasta nova."""
    docs = tmp_path / "docs"
    (docs / "sub").mkdir(parents=True)
    (docs / "guia.md").write_text(GUIDE, encoding="utf-8")
    (docs / "sub" / "notas.txt").write_text("Feira livre aos sábados na praça.", encoding="utf-8")
    (docs / "servicos.csv").write_text("nome,descricao\nPoda,Poda de árvore sob pedido\n", encoding="utf-8")
    (docs / "manual.pdf").write_bytes(minimal_pdf("Atendimento presencial das 8h as 17h"))
    (docs / "ignorado.docx").write_bytes(b"x")
    (docs / "quebrado.pdf").write_bytes(b"not a pdf")

    cache = EmbeddingCache(tmp_path / "cache.sqlite")
    store, emb = MemoryStore(), fake_embedder(cache)
    report = await ingest_folder(docs, store, emb)
    assert report.files == 4
    assert len(report.skipped) == 1 and report.skipped[0].startswith("quebrado.pdf")
    n = await store.count()
    assert n == report.chunks
    sources = {c.source for c in store._chunks.values()}
    assert sources == {"guia.md", "sub/notas.txt", "servicos.csv", "manual.pdf"}

    pdf_hit = (await hybrid_search("atendimento presencial", k=1, store=store, embedder=emb))[0]
    assert pdf_hit["source"] == "manual.pdf" and pdf_hit["page"] == 1

    # Reingerir: os mesmos ids substituem os trechos antigos e os embeddings vêm do cache.
    again = fake_embedder(cache)
    await ingest_folder(docs, store, again)
    assert await store.count() == n and again.calls == 0

    await ingest_folder(docs / "sub", store, again, reset=True)
    assert {c.source for c in store._chunks.values()} == {"notas.txt"}


async def test_ingest_missing_folder(tmp_path):
    """Garante que ingerir uma pasta que não existe levanta FileNotFoundError."""
    with pytest.raises(FileNotFoundError):
        await ingest_folder(tmp_path / "nope", MemoryStore(), fake_embedder())


# ---------------------------------------------------------------------------
# Ferramenta search_docs de ponta a ponta
# ---------------------------------------------------------------------------


def make_ctx() -> ToolContext:
    """Monta um ToolContext de teste em que todo pedido HTTP recebe 500."""
    return ToolContext(chat_id="c", settings=make_settings(),
                       http=httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(500))))


async def test_search_docs_tool_uses_the_index():
    """Garante que search_docs usa o índice instalado e devolve citação e cartão com o título da seção e o trecho."""
    search_mod.set_store(await build_store({"guia.md": GUIDE}))
    search_mod.set_embedder(fake_embedder())
    result = await run_tool("search_docs", {"query": "poste apagado", "k": 2}, make_ctx())
    assert result.status == "ok"
    assert result.citations[0].title == "Guia de Serviços > Iluminação pública"
    assert "protocolo 1746" in result.citations[0].snippet
    assert result.display["cards"][0]["title"] == result.citations[0].title


async def test_chat_turn_cites_indexed_document(make_client):
    """Garante que um turno do chat que usa search_docs emite a fonte do documento, mantém a citação [1] e manda o trecho ao modelo."""
    search_mod.set_store(await build_store({"guia.md": GUIDE}))
    search_mod.set_embedder(fake_embedder())
    client, script = make_client()
    script.push("router", decision("agent", query="poste"))
    script.push("answer", {"tool_calls": [{"name": "search_docs", "args": {"query": "poste apagado"}}]},
                "Registre pelo protocolo 1746 [1].")
    events = await post_chat(client, message="como peço conserto de poste apagado?")

    sources = [e for e in events if e["type"] == "source"]
    assert sources and sources[0]["title"].endswith("Iluminação pública") and sources[0]["kind"] == "doc"
    assert "[1]" in text_of(events)
    tool_msg = script.calls_for("answer")[1].messages[-1].content
    assert re.search(r"protocolo 1746", tool_msg)
