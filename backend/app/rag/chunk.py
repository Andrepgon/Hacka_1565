"""Structural chunking: one chunk never mixes two sections.

Each chunk keeps three things:
- `text`: literal slice of the source (the evidence shown and cited)
- metadata: source, title, section path, page, part i of n
- `embedding_text`: context lines (document, section, page) + the literal text.
  The context is only for the embedding; it is never shown as document text.

Long sections are cut at paragraph ends, then sentence ends, then between
words. Each new part starts with the tail of the previous one (overlap).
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
    chunk_id: str
    doc_id: str
    source: str  # file path relative to the ingested folder (or any id)
    title: str  # document title
    text: str  # literal text
    section: list[str] = field(default_factory=list)  # heading path, outermost first
    page: int | None = None
    part: int = 1
    parts: int = 1
    url: str | None = None
    metadata: dict = field(default_factory=dict)  # free extras (csv row, tags...)

    @property
    def section_label(self) -> str:
        return " > ".join(self.section)

    @property
    def embedding_text(self) -> str:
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
        """Title for citations: 'Document > Section (p. 3)'."""
        label = self.title
        if self.section:
            label += f" > {self.section[-1]}"
        if self.page is not None:
            label += f" (p. {self.page})"
        return label

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Chunk":
        known = {k: data[k] for k in cls.__dataclass_fields__ if k in data}
        return cls(**known)


def doc_id_for(source: str) -> str:
    return hashlib.sha256(source.encode("utf-8")).hexdigest()[:12]


# ---------------------------------------------------------------------------
# Splitting helpers
# ---------------------------------------------------------------------------


def split_paragraphs(text: str) -> list[str]:
    paras = re.split(r"\n\s*\n", text.replace("\r\n", "\n"))
    return [p.strip("\n") for p in paras if p.strip()]


def _best_cut(window: str, min_fill: float = 0.4) -> int:
    """Where to cut a window: line end > sentence end > space > hard cut."""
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
    """Cut a too-long paragraph into literal slices (see _best_cut)."""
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
    """Last ~overlap chars of text, starting at a word boundary."""
    if overlap <= 0 or not text:
        return ""
    if len(text) <= overlap:
        return text
    cut = text[-overlap:]
    space = cut.find(" ")
    return cut[space + 1:] if 0 <= space < len(cut) - 1 else cut


def pack(paragraphs: list[str], max_chars: int = DEFAULT_MAX_CHARS,
         overlap: int = DEFAULT_OVERLAP) -> list[str]:
    """Greedy pack of paragraphs into parts <= max_chars, with overlap between parts."""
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
            # overlap only when it still leaves room for the new piece
            cur = [tail] if tail and len(tail) + 2 + len(piece) <= max_chars else []
            size = len(tail) if cur else 0
            extra = len(piece) + (2 if cur else 0)
        cur.append(piece)
        size += extra
    if cur:
        parts.append("\n\n".join(cur))
    return parts


def split_markdown_sections(text: str) -> list[tuple[list[str], str]]:
    """[(heading path, body)] in document order. Ignores '#' inside code fences."""
    sections: list[tuple[list[str], str]] = []
    path: list[tuple[int, str]] = []
    body: list[str] = []
    in_fence = False

    def flush():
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
# Public chunkers (one per kind of source)
# ---------------------------------------------------------------------------


def _number(chunks: list[Chunk], doc_id: str) -> list[Chunk]:
    for i, c in enumerate(chunks):
        c.chunk_id = f"{doc_id}-{i:04d}"
    return chunks


def chunk_markdown(text: str, source: str, *, title: str | None = None, url: str | None = None,
                   max_chars: int = DEFAULT_MAX_CHARS, overlap: int = DEFAULT_OVERLAP) -> list[Chunk]:
    """Markdown or plain text. The first H1 becomes the title (if none given)."""
    sections = split_markdown_sections(text)
    if title is None:
        m = re.search(r"^#\s+(.+?)\s*#*\s*$", text, re.MULTILINE)
        title = m.group(1).strip() if m else Path(source).stem
    doc_id = doc_id_for(source)
    chunks: list[Chunk] = []
    for path, body in sections:
        if path and path[0] == title:
            path = path[1:]  # the title is already in the metadata
        parts = pack(split_paragraphs(body), max_chars, overlap)
        for i, part in enumerate(parts, 1):
            chunks.append(Chunk(chunk_id="", doc_id=doc_id, source=source, title=title, text=part,
                                section=list(path), part=i, parts=len(parts), url=url))
    return _number(chunks, doc_id)


def chunk_pages(pages: list[str], source: str, *, title: str, url: str | None = None,
                max_chars: int = DEFAULT_MAX_CHARS, overlap: int = DEFAULT_OVERLAP) -> list[Chunk]:
    """PDF-like sources: chunks never cross a page, so the page cited is exact."""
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
    """One chunk per row, as 'column: value' lines. Title/url columns are detected by name."""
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
