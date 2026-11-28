"""Corte estrutural em trechos (chunks): um trecho nunca mistura duas seções.

Cada trecho guarda três coisas:
- ``text``: fatia literal da fonte (a evidência mostrada e citada);
- metadados: fonte, título, caminho de seções, página, parte i de n;
- ``embedding_text``: linhas de contexto (documento, seção, página) + o texto literal.
  O contexto só serve ao embedding; nunca aparece como texto do documento.

Seções longas são cortadas no fim de parágrafo; um parágrafo longo demais é cortado no
fim de linha, depois no fim de frase, depois entre palavras. Cada parte nova começa com
o final da anterior (sobreposição).
"""

import csv
import hashlib
import io
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
FENCE = re.compile(r"^\s*(```|~~~)")
SENTENCE_END = re.compile(r"(?<=[.!?;:])\s+")

DEFAULT_MAX_CHARS = 1600
DEFAULT_OVERLAP = 200


@dataclass
class Chunk:
    """Um trecho de documento pronto para indexar e citar.

    Attributes:
        chunk_id: Id do trecho, "<doc_id>-<posição com 4 dígitos>" (ex.: "a1b2c3d4e5f6-0003").
        doc_id: Id do documento, derivado de ``source`` (ver ``doc_id_for``).
        source: Caminho do arquivo relativo à pasta ingerida, ou qualquer identificador.
        title: Título do documento.
        text: Texto literal do trecho.
        section: Caminho de títulos de seção, do mais externo ao mais interno; vazio se não houver.
        page: Página de origem (PDF), a partir de 1; None para fontes sem página.
        part: Número desta parte dentro da seção ou página, a partir de 1.
        parts: Total de partes em que a seção ou página foi cortada.
        url: Link da fonte, quando houver.
        metadata: Extras livres (ex.: {"row": 3} para a linha do CSV).
    """

    chunk_id: str
    doc_id: str
    source: str
    title: str
    text: str
    section: list[str] = field(default_factory=list)
    page: int | None = None
    part: int = 1
    parts: int = 1
    url: str | None = None
    metadata: dict = field(default_factory=dict)

    @property
    def section_label(self) -> str:
        """Caminho de seções em uma linha, separado por " > "; texto vazio se não houver seção."""
        return " > ".join(self.section)

    @property
    def embedding_text(self) -> str:
        """Texto enviado ao modelo de embedding: linhas de contexto seguidas do texto literal.

        As linhas são "Documento: ...", "Seção: ..." (se houver), "Página: ..." (se houver),
        "Parte i de n" (se houver mais de uma parte), "Conteúdo:" e o texto.
        """
        lines = [f"Documento: {self.title}"]
        if self.section:
            lines.append(f"Seção: {self.section_label}")
        if self.page is not None:
            lines.append(f"Página: {self.page}")
        if self.parts > 1:
            lines.append(f"Parte {self.part} de {self.parts}")
        lines.append("Conteúdo:")
        lines.append(self.text)
        return "\n".join(lines)

    @property
    def display_title(self) -> str:
        """Título usado nas citações: "Documento > Seção (p. 3)".

        Usa só a seção mais interna; a seção e a página só aparecem quando existem.
        """
        label = self.title
        if self.section:
            label += f" > {self.section[-1]}"
        if self.page is not None:
            label += f" (p. {self.page})"
        return label

    def to_dict(self) -> dict:
        """Devolve os campos do trecho como dicionário (formato de uma linha do chunks.jsonl)."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Chunk":
        """Monta um Chunk a partir de um dicionário, ignorando chaves que não são campos.

        Raises:
            TypeError: Se faltar um campo obrigatório (chunk_id, doc_id, source, title, text).
        """
        known = {k: data[k] for k in cls.__dataclass_fields__ if k in data}
        return cls(**known)


def doc_id_for(source: str) -> str:
    """Devolve o id do documento: os 12 primeiros caracteres hexadecimais do sha256 de ``source``.

    O mesmo caminho gera sempre o mesmo id, e é isso que permite à ingestão substituir os
    trechos de um arquivo reingerido.
    """
    return hashlib.sha256(source.encode("utf-8")).hexdigest()[:12]


# ---------------------------------------------------------------------------
# Funções auxiliares de corte
# ---------------------------------------------------------------------------


def split_paragraphs(text: str) -> list[str]:
    """Separa o texto em parágrafos nas linhas em branco.

    Returns:
        Parágrafos na ordem do texto, sem as quebras de linha das pontas. Parágrafos só com
        espaços são descartados; lista vazia se o texto não tiver conteúdo.
    """
    paras = re.split(r"\n\s*\n", text.replace("\r\n", "\n"))
    return [p.strip("\n") for p in paras if p.strip()]


def _best_cut(window: str, min_fill: float = 0.4) -> int:
    """Escolhe onde cortar uma janela de texto: fim de linha, fim de frase, espaço ou corte seco.

    Só aceita um ponto de corte que deixe pelo menos ``min_fill`` da janela na parte de
    cima, para não gerar pedaços minúsculos. Testa nesta ordem: última quebra de linha,
    último fim de frase (depois de . ! ? ; :), último espaço; se nenhum servir, corta no fim
    da janela.

    Args:
        window: Texto candidato, já limitado ao tamanho máximo.
        min_fill: Fração mínima da janela que deve ficar antes do corte. Padrão 0.4.

    Returns:
        Posição (índice em caracteres) onde a parte de cima termina.
    """
    floor = int(len(window) * min_fill)
    nl = window.rfind("\n")
    if nl >= floor:
        return nl + 1
    ends = [m.end() for m in SENTENCE_END.finditer(window) if m.end() >= floor]
    if ends:
        return ends[-1]
    space = window.rfind(" ")
    if space >= floor:
        return space + 1
    return len(window)


def _split_long(piece: str, max_chars: int) -> list[str]:
    """Corta um parágrafo longo demais em fatias literais de até ``max_chars`` (ver ``_best_cut``).

    Args:
        piece: O parágrafo.
        max_chars: Tamanho máximo de cada fatia, em caracteres.

    Returns:
        As fatias na ordem do texto, sem espaços nas bordas do corte. O próprio parágrafo
        numa lista se ele já couber; lista vazia se ele só tiver espaços.
    """
    out: list[str] = []
    while len(piece) > max_chars:
        cut = _best_cut(piece[:max_chars])
        head, piece = piece[:cut].rstrip(), piece[cut:].lstrip()
        if head:
            out.append(head)
    if piece.strip():
        out.append(piece)
    return out


def _tail(text: str, overlap: int) -> str:
    """Devolve os últimos ~``overlap`` caracteres do texto, começando no início de uma palavra.

    Args:
        text: Parte já fechada.
        overlap: Tamanho desejado da sobreposição, em caracteres.

    Returns:
        Os últimos ``overlap`` caracteres sem o que vem até o primeiro espaço (a palavra que
        pode ter sido cortada). Se a janela não tiver espaço, ou só tiver um no último
        caractere, volta a janela inteira. O texto inteiro se ele couber em ``overlap``;
        texto vazio se ``overlap`` <= 0 ou o texto estiver vazio.
    """
    if overlap <= 0 or not text:
        return ""
    if len(text) <= overlap:
        return text
    cut = text[-overlap:]
    space = cut.find(" ")
    return cut[space + 1:] if 0 <= space < len(cut) - 1 else cut


def pack(paragraphs: list[str], max_chars: int = DEFAULT_MAX_CHARS,
         overlap: int = DEFAULT_OVERLAP) -> list[str]:
    """Junta parágrafos em partes de até ``max_chars``, em ordem, com sobreposição entre partes.

    Parágrafos maiores que o limite são cortados antes (``_split_long``). Cada parte recebe
    parágrafos inteiros, separados por linha em branco, até não caber o próximo. A parte
    seguinte começa com o final da anterior (``_tail``) só se ainda sobrar espaço para o
    parágrafo novo.

    Args:
        paragraphs: Parágrafos na ordem do documento.
        max_chars: Tamanho máximo de cada parte, em caracteres. Padrão 1600.
        overlap: Caracteres repetidos do final de uma parte no início da seguinte. Padrão 200.

    Returns:
        As partes na ordem do documento; lista vazia se não houver parágrafos.
    """
    pieces: list[str] = []
    for p in paragraphs:
        pieces.extend(_split_long(p, max_chars))
    parts: list[str] = []
    cur: list[str] = []
    size = 0
    for piece in pieces:
        extra = len(piece) + (2 if cur else 0)
        if cur and size + extra > max_chars:
            parts.append("\n\n".join(cur))
            tail = _tail(parts[-1], overlap)
            # A sobreposição só entra se ainda couber o pedaço novo na mesma parte.
            cur = [tail] if tail and len(tail) + 2 + len(piece) <= max_chars else []
            size = len(tail) if cur else 0
            extra = len(piece) + (2 if cur else 0)
        cur.append(piece)
        size += extra
    if cur:
        parts.append("\n\n".join(cur))
    return parts


def split_markdown_sections(text: str) -> list[tuple[list[str], str]]:
    """Divide um Markdown pelas linhas de título (# a ######).

    Linhas com "#" dentro de blocos de código (``` ou ~~~) não contam como título.
    Um título de nível n fecha os títulos de nível n ou maior abertos antes dele.

    Args:
        text: Markdown ou texto puro.

    Returns:
        Tuplas (caminho de títulos do mais externo ao mais interno, corpo da seção), na
        ordem do documento. Seções sem corpo ficam de fora; o texto antes do primeiro título
        vem com caminho vazio. Lista vazia se não houver conteúdo.
    """
    sections: list[tuple[list[str], str]] = []
    path: list[tuple[int, str]] = []
    body: list[str] = []
    in_fence = False

    def flush():
        """Fecha a seção corrente: guarda o corpo (se não for vazio) com o caminho atual e esvazia o buffer."""
        content = "\n".join(body).strip()
        if content:
            sections.append(([name for _, name in path], content))
        body.clear()

    for line in text.replace("\r\n", "\n").split("\n"):
        if FENCE.match(line):
            in_fence = not in_fence
        m = None if in_fence else HEADING.match(line)
        if m:
            flush()
            level = len(m.group(1))
            path = [(lv, name) for lv, name in path if lv < level]
            path.append((level, m.group(2).strip()))
        else:
            body.append(line)
    flush()
    return sections


# ---------------------------------------------------------------------------
# Cortadores públicos (um por tipo de fonte)
# ---------------------------------------------------------------------------


def _number(chunks: list[Chunk], doc_id: str) -> list[Chunk]:
    """Preenche o chunk_id de cada trecho como "<doc_id>-0000", "<doc_id>-0001"... e devolve a mesma lista."""
    for i, c in enumerate(chunks):
        c.chunk_id = f"{doc_id}-{i:04d}"
    return chunks


def chunk_markdown(text: str, source: str, *, title: str | None = None, url: str | None = None,
                   max_chars: int = DEFAULT_MAX_CHARS, overlap: int = DEFAULT_OVERLAP) -> list[Chunk]:
    """Corta um Markdown ou texto puro em trechos, seção por seção.

    Args:
        text: Conteúdo do arquivo.
        source: Identificador da fonte (caminho relativo); define o doc_id.
        title: Título do documento. None usa o primeiro título de nível 1 ("# ...") ou, sem
            ele, o nome do arquivo sem extensão.
        url: Link gravado em todos os trechos.
        max_chars: Tamanho máximo de cada trecho, em caracteres.
        overlap: Sobreposição entre partes da mesma seção, em caracteres.

    Returns:
        Trechos na ordem do documento, já numerados. Quando o primeiro nível do caminho de
        seções é igual ao título, ele sai do caminho (já está no título). Lista vazia se o
        texto não tiver conteúdo.
    """
    sections = split_markdown_sections(text)
    if title is None:
        m = re.search(r"^#\s+(.+?)\s*#*\s*$", text, re.MULTILINE)
        title = m.group(1).strip() if m else Path(source).stem
    doc_id = doc_id_for(source)
    chunks: list[Chunk] = []
    for path, body in sections:
        if path and path[0] == title:
            path = path[1:]
        parts = pack(split_paragraphs(body), max_chars, overlap)
        for i, part in enumerate(parts, 1):
            chunks.append(Chunk(chunk_id="", doc_id=doc_id, source=source, title=title, text=part,
                                section=list(path), part=i, parts=len(parts), url=url))
    return _number(chunks, doc_id)


def chunk_pages(pages: list[str], source: str, *, title: str, url: str | None = None,
                max_chars: int = DEFAULT_MAX_CHARS, overlap: int = DEFAULT_OVERLAP) -> list[Chunk]:
    """Corta uma fonte paginada (PDF) em trechos que nunca atravessam a página, para a página citada ser exata.

    Args:
        pages: Texto de cada página, na ordem; a primeira é a página 1.
        source: Identificador da fonte (caminho relativo); define o doc_id.
        title: Título do documento.
        url: Link gravado em todos os trechos.
        max_chars: Tamanho máximo de cada trecho, em caracteres.
        overlap: Sobreposição entre partes da mesma página, em caracteres.

    Returns:
        Trechos na ordem das páginas, já numerados. Páginas sem texto não geram trecho;
        lista vazia se nenhuma página tiver texto (ex.: PDF escaneado).
    """
    doc_id = doc_id_for(source)
    chunks: list[Chunk] = []
    for page_no, page_text in enumerate(pages, 1):
        parts = pack(split_paragraphs(page_text), max_chars, overlap)
        for i, part in enumerate(parts, 1):
            chunks.append(Chunk(chunk_id="", doc_id=doc_id, source=source, title=title, text=part,
                                page=page_no, part=i, parts=len(parts), url=url))
    return _number(chunks, doc_id)


TITLE_COLUMNS = ("title", "titulo", "título", "nome", "name", "servico", "serviço", "item")
URL_COLUMNS = ("url", "link", "href")


def chunk_csv(text: str, source: str, *, title: str | None = None,
              max_chars: int = DEFAULT_MAX_CHARS) -> list[Chunk]:
    """Corta um CSV em um trecho por linha, escrito como linhas "coluna: valor".

    O separador (vírgula, ponto e vírgula, tabulação ou barra vertical) é detectado nos
    primeiros 4096 caracteres; se a detecção falhar, usa vírgula. A coluna de título é a
    primeira de ``TITLE_COLUMNS`` presente (sem diferenciar maiúsculas) ou, sem nenhuma, a
    primeira coluna; a de link é a primeira de ``URL_COLUMNS`` presente.

    Args:
        text: Conteúdo do arquivo CSV com cabeçalho.
        source: Identificador da fonte (caminho relativo); define o doc_id.
        title: Título do documento. None usa o nome do arquivo sem extensão.
        max_chars: Tamanho máximo do texto de cada trecho; o excedente é cortado.

    Returns:
        Trechos na ordem das linhas, já numerados. A seção é o valor da coluna de título ou
        "Linha N"; ``metadata["row"]`` guarda o número da linha de dados (a partir de 1).
        Colunas vazias ficam fora do texto e linhas totalmente vazias são puladas.
    """
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    fields = [f for f in (reader.fieldnames or []) if f]
    lower = {f.strip().lower(): f for f in fields}
    title_col = next((lower[c] for c in TITLE_COLUMNS if c in lower), fields[0] if fields else None)
    url_col = next((lower[c] for c in URL_COLUMNS if c in lower), None)
    doc_title = title or Path(source).stem
    doc_id = doc_id_for(source)
    chunks: list[Chunk] = []
    for row_no, row in enumerate(reader, 1):
        values = {k.strip(): (v or "").strip() for k, v in row.items() if k}
        if not any(values.values()):
            continue
        body = "\n".join(f"{k}: {v}" for k, v in values.items() if v)
        row_title = values.get(title_col.strip(), "") if title_col else ""
        chunks.append(Chunk(
            chunk_id="", doc_id=doc_id, source=source, title=doc_title, text=body[:max_chars],
            section=[row_title or f"Linha {row_no}"],
            url=(values.get(url_col.strip()) or None) if url_col else None,
            metadata={"row": row_no},
        ))
    return _number(chunks, doc_id)
