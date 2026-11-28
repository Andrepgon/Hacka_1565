"""Persistência do chat do template: chats, mensagens e registros de proposta confirmada.

- MemoryStore (padrão): nada a configurar; perde tudo ao reiniciar.
- SQLiteStore: defina SQLITE_PATH (ex.: data/chats.db).
- PostgresStore: defina DATABASE_URL (funciona com o pooler do Supabase; prepared statements
  desligados).

Os três têm a mesma interface assíncrona (`ChatStore`), usada pelo turno do chat. Os campos JSON
(sources, meta, pending) ficam em colunas TEXT para o SQL servir aos dois bancos.

O `main.py` cria este armazém no boot (`make_store`) e chama `init()`, que cria as tabelas
`app_chats`, `app_messages` e `app_records` no banco configurado. O `/health` faz `ping()` nele.
O conteúdo só é usado pelo chat do template. Não confundir com o `MemoryStore` de
`app/rag/store.py`, que guarda vetores do RAG, nem com os armazéns do pré-dado e do pós-dado.
"""

import json
import sqlite3
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

from app.settings import Settings


def now_iso() -> str:
    """Devolve o instante atual em UTC no formato ISO 8601, com fuso."""
    return datetime.now(UTC).isoformat()


def new_id() -> str:
    """Devolve um id novo: UUID4 em 32 caracteres hexadecimais, sem hífens."""
    return uuid.uuid4().hex


class ChatStore(Protocol):
    """Interface assíncrona comum aos armazéns do chat.

    Um chat é um dicionário `{"id", "created_at", "summary", "summarized_count", "pending"}`.
    Uma mensagem é `{"id", "chat_id", "role", "content", "sources", "meta", "client_message_id",
    "reply_to", "created_at"}`.
    """

    async def ensure_chat(self, chat_id: str) -> None:
        """Cria o chat vazio se ele ainda não existe; não mexe num chat existente."""
        ...

    async def get_chat(self, chat_id: str) -> dict | None:
        """Devolve uma cópia do chat, com `pending` já como dicionário, ou None se não existe."""
        ...

    async def update_chat(self, chat_id: str, **fields: Any) -> None:
        """Altera campos do chat; só aceita os nomes de `CHAT_FIELDS`.

        Raises:
            ValueError: Algum campo fora de `CHAT_FIELDS`.
        """
        ...

    async def list_messages(self, chat_id: str) -> list[dict]:
        """Devolve as mensagens do chat em ordem de gravação; lista vazia se não houver."""
        ...

    async def add_message(self, chat_id: str, role: str, content: str, *, sources: list | None = None,
                          meta: dict | None = None, client_message_id: str | None = None,
                          reply_to: str | None = None) -> dict:
        """Acrescenta uma mensagem ao fim do chat e devolve a mensagem gravada.

        Args:
            chat_id: Id do chat.
            role: `user` ou `assistant`.
            content: Texto da mensagem.
            sources: Fontes citadas (campos do evento `source`); None vira lista vazia.
            meta: Dados extras (ação, versão do prompt, custo); None vira dicionário vazio.
            client_message_id: Id dado pelo cliente à mensagem do usuário.
            reply_to: Na resposta do assistente, o `client_message_id` da pergunta.
        """
        ...

    async def has_client_message(self, chat_id: str, client_message_id: str) -> bool:
        """Diz se o chat já tem uma mensagem com esse `client_message_id`."""
        ...

    async def find_reply(self, chat_id: str, client_message_id: str) -> dict | None:
        """Devolve a primeira resposta do assistente a esse `client_message_id`, ou None."""
        ...

    async def add_record(self, chat_id: str, kind: str, data: dict) -> str:
        """Grava um registro de proposta confirmada e devolve o id novo."""
        ...

    async def init(self) -> None:
        """Prepara o armazém (nos bancos SQL, cria as tabelas se não existem)."""
        ...

    async def ping(self) -> bool:
        """Diz se o armazém responde; não levanta erro."""
        ...

    async def close(self) -> None:
        """Libera os recursos do armazém no desligamento do app."""
        ...


# Os únicos campos do chat que update_chat aceita.
CHAT_FIELDS = ("summary", "summarized_count", "pending")


# ---------------------------------------------------------------------------
# Memória
# ---------------------------------------------------------------------------


class MemoryStore:
    """Armazém do chat em dicionários na memória do processo; perde tudo ao reiniciar.

    Também é o armazém de reserva quando o banco configurado falha no boot (`main.py`).

    Attributes:
        chats: Chat por id.
        messages: Lista de mensagens por id de chat, em ordem de gravação.
        records: Registros de propostas confirmadas, em ordem de gravação.
    """

    def __init__(self) -> None:
        """Começa sem chats, mensagens nem registros."""
        self.chats: dict[str, dict] = {}
        self.messages: dict[str, list[dict]] = {}
        self.records: list[dict] = []

    async def ensure_chat(self, chat_id: str) -> None:
        """Cria o chat vazio, com lista de mensagens vazia, se ele ainda não existe."""
        if chat_id not in self.chats:
            self.chats[chat_id] = {"id": chat_id, "created_at": now_iso(), "summary": "",
                                   "summarized_count": 0, "pending": None}
            self.messages[chat_id] = []

    async def get_chat(self, chat_id: str) -> dict | None:
        """Devolve uma cópia rasa do chat, ou None se não existe."""
        chat = self.chats.get(chat_id)
        return dict(chat) if chat else None

    async def update_chat(self, chat_id: str, **fields: Any) -> None:
        """Altera os campos do chat na memória.

        Raises:
            ValueError: Algum campo fora de `CHAT_FIELDS`.
            KeyError: O chat não existe (o turno sempre chama `ensure_chat` antes).
        """
        unknown = set(fields) - set(CHAT_FIELDS)
        if unknown:
            raise ValueError(f"unknown chat fields: {unknown}")
        self.chats[chat_id].update(fields)

    async def list_messages(self, chat_id: str) -> list[dict]:
        """Devolve cópias rasas das mensagens do chat, em ordem de gravação; vazia se não houver."""
        return [dict(m) for m in self.messages.get(chat_id, [])]

    async def add_message(self, chat_id, role, content, *, sources=None, meta=None,
                          client_message_id=None, reply_to=None) -> dict:
        """Acrescenta a mensagem ao fim da lista do chat e devolve uma cópia rasa dela (veja `ChatStore.add_message`)."""
        msg = {"id": new_id(), "chat_id": chat_id, "role": role, "content": content,
               "sources": sources or [], "meta": meta or {}, "client_message_id": client_message_id,
               "reply_to": reply_to, "created_at": now_iso()}
        self.messages.setdefault(chat_id, []).append(msg)
        return dict(msg)

    async def has_client_message(self, chat_id, client_message_id) -> bool:
        """Diz se alguma mensagem do chat tem esse `client_message_id`."""
        return any(m["client_message_id"] == client_message_id for m in self.messages.get(chat_id, []))

    async def find_reply(self, chat_id, client_message_id) -> dict | None:
        """Devolve uma cópia da primeira resposta do assistente com `reply_to` igual ao id, ou None."""
        for m in self.messages.get(chat_id, []):
            if m["role"] == "assistant" and m["reply_to"] == client_message_id:
                return dict(m)
        return None

    async def add_record(self, chat_id, kind, data) -> str:
        """Guarda o registro na lista `records` e devolve o id novo."""
        rec = {"id": new_id(), "chat_id": chat_id, "kind": kind, "data": data, "created_at": now_iso()}
        self.records.append(rec)
        return rec["id"]

    async def init(self) -> None:
        """Não faz nada: a memória não precisa de preparo."""
        pass

    async def ping(self) -> bool:
        """Devolve sempre True."""
        return True

    async def close(self) -> None:
        """Não faz nada."""
        pass


# ---------------------------------------------------------------------------
# SQL (SQLite e Postgres usam as mesmas consultas; "?" vira "%s" no Postgres)
# ---------------------------------------------------------------------------

# Tabelas do chat. `seq` guarda a ordem das mensagens dentro de cada chat.

SCHEMA = [
    """CREATE TABLE IF NOT EXISTS app_chats (
        id TEXT PRIMARY KEY, created_at TEXT NOT NULL, summary TEXT NOT NULL DEFAULT '',
        summarized_count INTEGER NOT NULL DEFAULT 0, pending TEXT)""",
    """CREATE TABLE IF NOT EXISTS app_messages (
        id TEXT PRIMARY KEY, chat_id TEXT NOT NULL, seq INTEGER NOT NULL, role TEXT NOT NULL,
        content TEXT NOT NULL, sources TEXT, meta TEXT, client_message_id TEXT, reply_to TEXT,
        created_at TEXT NOT NULL)""",
    "CREATE INDEX IF NOT EXISTS app_messages_chat ON app_messages (chat_id, seq)",
    """CREATE TABLE IF NOT EXISTS app_records (
        id TEXT PRIMARY KEY, chat_id TEXT, kind TEXT NOT NULL, data TEXT NOT NULL,
        created_at TEXT NOT NULL)""",
]

MESSAGE_COLS = "id, chat_id, role, content, sources, meta, client_message_id, reply_to, created_at"


def _message_row(row) -> dict:
    """Converte uma linha com as colunas de `MESSAGE_COLS` em dicionário de mensagem, com `sources` e `meta` já lidos do JSON."""
    keys = [c.strip() for c in MESSAGE_COLS.split(",")]
    msg = dict(zip(keys, row))
    msg["sources"] = json.loads(msg["sources"] or "[]")
    msg["meta"] = json.loads(msg["meta"] or "{}")
    return msg


class _SQLStore:
    """Consultas comuns ao SQLite e ao Postgres; as subclasses implementam `_fetch` e `_exec`.

    As consultas usam `?` como marcador de parâmetro.
    """

    async def _fetch(self, sql: str, params: tuple = ()) -> list[tuple]:
        """Roda uma consulta e devolve as linhas como tuplas.

        Raises:
            NotImplementedError: Sempre, nesta classe base.
        """
        raise NotImplementedError

    async def _exec(self, sql: str, params: tuple = ()) -> None:
        """Roda um comando sem resultado.

        Raises:
            NotImplementedError: Sempre, nesta classe base.
        """
        raise NotImplementedError

    async def init(self) -> None:
        """Cria as tabelas e o índice de `SCHEMA`, se ainda não existem."""
        for ddl in SCHEMA:
            await self._exec(ddl)

    async def ensure_chat(self, chat_id: str) -> None:
        """Insere o chat com os valores padrão; se o id já existe, não faz nada."""
        await self._exec("INSERT INTO app_chats (id, created_at) VALUES (?, ?) ON CONFLICT (id) DO NOTHING",
                         (chat_id, now_iso()))

    async def get_chat(self, chat_id: str) -> dict | None:
        """Lê o chat e devolve o dicionário, com `pending` convertido do JSON, ou None se não existe."""
        rows = await self._fetch(
            "SELECT id, created_at, summary, summarized_count, pending FROM app_chats WHERE id = ?", (chat_id,))
        if not rows:
            return None
        id_, created, summary, count, pending = rows[0]
        return {"id": id_, "created_at": created, "summary": summary, "summarized_count": count,
                "pending": json.loads(pending) if pending else None}

    async def update_chat(self, chat_id: str, **fields: Any) -> None:
        """Altera os campos do chat, um UPDATE por campo; `pending` é gravado como JSON (None vira NULL).

        Um chat que não existe não gera erro: o UPDATE não altera nenhuma linha. O nome da coluna
        entra no SQL direto, por isso a checagem contra `CHAT_FIELDS` vem antes.

        Raises:
            ValueError: Algum campo fora de `CHAT_FIELDS`.
        """
        unknown = set(fields) - set(CHAT_FIELDS)
        if unknown:
            raise ValueError(f"unknown chat fields: {unknown}")
        for key, value in fields.items():
            if key == "pending":
                value = json.dumps(value, ensure_ascii=False) if value is not None else None
            await self._exec(f"UPDATE app_chats SET {key} = ? WHERE id = ?", (value, chat_id))

    async def list_messages(self, chat_id: str) -> list[dict]:
        """Devolve as mensagens do chat em ordem de `seq`; vazia se não houver."""
        rows = await self._fetch(f"SELECT {MESSAGE_COLS} FROM app_messages WHERE chat_id = ? ORDER BY seq",
                                 (chat_id,))
        return [_message_row(r) for r in rows]

    async def add_message(self, chat_id, role, content, *, sources=None, meta=None,
                          client_message_id=None, reply_to=None) -> dict:
        """Grava a mensagem com `seq` = maior `seq` do chat + 1 e devolve a mensagem gravada.

        A leitura do maior `seq` e a inserção são dois comandos separados; quem chama é o turno,
        que roda sob a trava por chat (`Services.locks`). Veja `ChatStore.add_message` para os
        argumentos.
        """
        rows = await self._fetch("SELECT COALESCE(MAX(seq), 0) FROM app_messages WHERE chat_id = ?", (chat_id,))
        msg = {"id": new_id(), "chat_id": chat_id, "role": role, "content": content,
               "sources": sources or [], "meta": meta or {}, "client_message_id": client_message_id,
               "reply_to": reply_to, "created_at": now_iso()}
        await self._exec(
            "INSERT INTO app_messages (id, chat_id, seq, role, content, sources, meta, client_message_id,"
            " reply_to, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (msg["id"], chat_id, int(rows[0][0]) + 1, role, content,
             json.dumps(msg["sources"], ensure_ascii=False), json.dumps(msg["meta"], ensure_ascii=False),
             client_message_id, reply_to, msg["created_at"]),
        )
        return msg

    async def has_client_message(self, chat_id, client_message_id) -> bool:
        """Diz se alguma mensagem do chat tem esse `client_message_id`."""
        rows = await self._fetch("SELECT 1 FROM app_messages WHERE chat_id = ? AND client_message_id = ?",
                                 (chat_id, client_message_id))
        return bool(rows)

    async def find_reply(self, chat_id, client_message_id) -> dict | None:
        """Devolve a primeira resposta do assistente (menor `seq`) com `reply_to` igual ao id, ou None."""
        rows = await self._fetch(
            f"SELECT {MESSAGE_COLS} FROM app_messages WHERE chat_id = ? AND role = 'assistant'"
            " AND reply_to = ? ORDER BY seq LIMIT 1", (chat_id, client_message_id))
        return _message_row(rows[0]) if rows else None

    async def add_record(self, chat_id, kind, data) -> str:
        """Grava o registro em `app_records`, com `data` em JSON, e devolve o id novo."""
        rec_id = new_id()
        await self._exec("INSERT INTO app_records (id, chat_id, kind, data, created_at) VALUES (?, ?, ?, ?, ?)",
                         (rec_id, chat_id, kind, json.dumps(data, ensure_ascii=False), now_iso()))
        return rec_id

    async def ping(self) -> bool:
        """Roda `SELECT 1` e devolve True se funcionou; qualquer erro vira False."""
        try:
            await self._fetch("SELECT 1")
            return True
        except Exception:
            return False

    async def close(self) -> None:
        """Não faz nada; o SQLite sobrescreve para fechar a conexão."""
        pass


class SQLiteStore(_SQLStore):
    """Armazém do chat num arquivo SQLite, com uma única conexão sqlite3.

    As chamadas ao sqlite3 são síncronas e bloqueiam o laço de eventos enquanto rodam; a base
    considera isso suficiente para um hackathon.
    """

    def __init__(self, path: str):
        """Cria a pasta do arquivo, se faltar, abre a conexão e liga o modo WAL do SQLite.

        Args:
            path: Caminho do arquivo do banco (SQLITE_PATH).
        """
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.execute("PRAGMA journal_mode=WAL")

    async def _fetch(self, sql, params=()):
        """Roda a consulta e devolve todas as linhas."""
        return self.conn.execute(sql, params).fetchall()

    async def _exec(self, sql, params=()):
        """Roda o comando e confirma (commit) na hora."""
        self.conn.execute(sql, params)
        self.conn.commit()

    async def close(self) -> None:
        """Fecha a conexão com o arquivo."""
        self.conn.close()


class PostgresStore(_SQLStore):
    """Armazém do chat no Postgres, com uma conexão curta por consulta e sem pool de conexões.

    Abrir uma conexão por consulta é simples e funciona com o pooler de transação do Supabase.
    """

    def __init__(self, url: str):
        """Guarda a URL de conexão (DATABASE_URL); nenhuma conexão é aberta aqui."""
        self.url = url

    async def _connect(self):
        """Abre e devolve uma conexão assíncrona do psycopg, em autocommit e sem prepared statements."""
        import psycopg

        # prepare_threshold=None: o pooler de transação do Supabase não aceita prepared statements.
        return await psycopg.AsyncConnection.connect(self.url, autocommit=True, prepare_threshold=None)

    async def _fetch(self, sql, params=()):
        """Troca `?` por `%s`, roda a consulta numa conexão nova e devolve todas as linhas."""
        async with await self._connect() as conn:
            cur = await conn.execute(sql.replace("?", "%s"), params)
            return await cur.fetchall()

    async def _exec(self, sql, params=()):
        """Troca `?` por `%s` e roda o comando numa conexão nova."""
        async with await self._connect() as conn:
            await conn.execute(sql.replace("?", "%s"), params)


def make_store(settings: Settings) -> ChatStore:
    """Escolhe o armazém do chat pelas configurações e o devolve, ainda sem `init()`.

    Ordem: DATABASE_URL (Postgres), depois SQLITE_PATH (SQLite), senão memória. Os armazéns SQL
    precisam de `await store.init()`, que o `main.py` faz no boot.
    """
    if settings.database_url:
        return PostgresStore(settings.database_url)
    if settings.sqlite_path:
        return SQLiteStore(settings.sqlite_path)
    return MemoryStore()
