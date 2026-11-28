"""Chat persistence.

- MemoryStore (default): nothing to configure, lost on restart.
- SQLiteStore: set SQLITE_PATH=data/chats.db.
- PostgresStore: set DATABASE_URL (Supabase pooler works; prepared statements off).

All three share the same small async interface used by the turn runner.
JSON fields (sources, meta, pending) are stored as TEXT to keep SQL portable.
"""

import json
import sqlite3
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

from app.settings import Settings


def now_iso() -> str:
    return datetime.now(UTC).isoformat()


def new_id() -> str:
    return uuid.uuid4().hex


class ChatStore(Protocol):
    async def ensure_chat(self, chat_id: str) -> None: ...
    async def get_chat(self, chat_id: str) -> dict | None: ...
    async def update_chat(self, chat_id: str, **fields: Any) -> None: ...
    async def list_messages(self, chat_id: str) -> list[dict]: ...
    async def add_message(self, chat_id: str, role: str, content: str, *, sources: list | None = None,
                          meta: dict | None = None, client_message_id: str | None = None,
                          reply_to: str | None = None) -> dict: ...
    async def has_client_message(self, chat_id: str, client_message_id: str) -> bool: ...
    async def find_reply(self, chat_id: str, client_message_id: str) -> dict | None: ...
    async def add_record(self, chat_id: str, kind: str, data: dict) -> str: ...
    async def init(self) -> None: ...
    async def ping(self) -> bool: ...
    async def close(self) -> None: ...


CHAT_FIELDS = ("summary", "summarized_count", "pending")


# ---------------------------------------------------------------------------
# Memory
# ---------------------------------------------------------------------------


class MemoryStore:
    def __init__(self) -> None:
        self.chats: dict[str, dict] = {}
        self.messages: dict[str, list[dict]] = {}
        self.records: list[dict] = []

    async def ensure_chat(self, chat_id: str) -> None:
        if chat_id not in self.chats:
            self.chats[chat_id] = {"id": chat_id, "created_at": now_iso(), "summary": "",
                                   "summarized_count": 0, "pending": None}
            self.messages[chat_id] = []

    async def get_chat(self, chat_id: str) -> dict | None:
        chat = self.chats.get(chat_id)
        return dict(chat) if chat else None

    async def update_chat(self, chat_id: str, **fields: Any) -> None:
        unknown = set(fields) - set(CHAT_FIELDS)
        if unknown:
            raise ValueError(f"unknown chat fields: {unknown}")
        self.chats[chat_id].update(fields)

    async def list_messages(self, chat_id: str) -> list[dict]:
        return [dict(m) for m in self.messages.get(chat_id, [])]

    async def add_message(self, chat_id, role, content, *, sources=None, meta=None,
                          client_message_id=None, reply_to=None) -> dict:
        msg = {"id": new_id(), "chat_id": chat_id, "role": role, "content": content,
               "sources": sources or [], "meta": meta or {}, "client_message_id": client_message_id,
               "reply_to": reply_to, "created_at": now_iso()}
        self.messages.setdefault(chat_id, []).append(msg)
        return dict(msg)

    async def has_client_message(self, chat_id, client_message_id) -> bool:
        return any(m["client_message_id"] == client_message_id for m in self.messages.get(chat_id, []))

    async def find_reply(self, chat_id, client_message_id) -> dict | None:
        for m in self.messages.get(chat_id, []):
            if m["role"] == "assistant" and m["reply_to"] == client_message_id:
                return dict(m)
        return None

    async def add_record(self, chat_id, kind, data) -> str:
        rec = {"id": new_id(), "chat_id": chat_id, "kind": kind, "data": data, "created_at": now_iso()}
        self.records.append(rec)
        return rec["id"]

    async def init(self) -> None:
        pass

    async def ping(self) -> bool:
        return True

    async def close(self) -> None:
        pass


# ---------------------------------------------------------------------------
# SQL (SQLite and Postgres share the queries; "?" becomes "%s" for Postgres)
# ---------------------------------------------------------------------------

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
    keys = [c.strip() for c in MESSAGE_COLS.split(",")]
    msg = dict(zip(keys, row))
    msg["sources"] = json.loads(msg["sources"] or "[]")
    msg["meta"] = json.loads(msg["meta"] or "{}")
    return msg


class _SQLStore:
    """Queries shared by SQLite and Postgres. Subclasses implement _fetch/_exec."""

    async def _fetch(self, sql: str, params: tuple = ()) -> list[tuple]:
        raise NotImplementedError

    async def _exec(self, sql: str, params: tuple = ()) -> None:
        raise NotImplementedError

    async def init(self) -> None:
        for ddl in SCHEMA:
            await self._exec(ddl)

    async def ensure_chat(self, chat_id: str) -> None:
        await self._exec("INSERT INTO app_chats (id, created_at) VALUES (?, ?) ON CONFLICT (id) DO NOTHING",
                         (chat_id, now_iso()))

    async def get_chat(self, chat_id: str) -> dict | None:
        rows = await self._fetch(
            "SELECT id, created_at, summary, summarized_count, pending FROM app_chats WHERE id = ?", (chat_id,))
        if not rows:
            return None
        id_, created, summary, count, pending = rows[0]
        return {"id": id_, "created_at": created, "summary": summary, "summarized_count": count,
                "pending": json.loads(pending) if pending else None}

    async def update_chat(self, chat_id: str, **fields: Any) -> None:
        unknown = set(fields) - set(CHAT_FIELDS)
        if unknown:
            raise ValueError(f"unknown chat fields: {unknown}")
        for key, value in fields.items():
            if key == "pending":
                value = json.dumps(value, ensure_ascii=False) if value is not None else None
            await self._exec(f"UPDATE app_chats SET {key} = ? WHERE id = ?", (value, chat_id))

    async def list_messages(self, chat_id: str) -> list[dict]:
        rows = await self._fetch(f"SELECT {MESSAGE_COLS} FROM app_messages WHERE chat_id = ? ORDER BY seq",
                                 (chat_id,))
        return [_message_row(r) for r in rows]

    async def add_message(self, chat_id, role, content, *, sources=None, meta=None,
                          client_message_id=None, reply_to=None) -> dict:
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
        rows = await self._fetch("SELECT 1 FROM app_messages WHERE chat_id = ? AND client_message_id = ?",
                                 (chat_id, client_message_id))
        return bool(rows)

    async def find_reply(self, chat_id, client_message_id) -> dict | None:
        rows = await self._fetch(
            f"SELECT {MESSAGE_COLS} FROM app_messages WHERE chat_id = ? AND role = 'assistant'"
            " AND reply_to = ? ORDER BY seq LIMIT 1", (chat_id, client_message_id))
        return _message_row(rows[0]) if rows else None

    async def add_record(self, chat_id, kind, data) -> str:
        rec_id = new_id()
        await self._exec("INSERT INTO app_records (id, chat_id, kind, data, created_at) VALUES (?, ?, ?, ?, ?)",
                         (rec_id, chat_id, kind, json.dumps(data, ensure_ascii=False), now_iso()))
        return rec_id

    async def ping(self) -> bool:
        try:
            await self._fetch("SELECT 1")
            return True
        except Exception:
            return False

    async def close(self) -> None:
        pass


class SQLiteStore(_SQLStore):
    """One sqlite3 connection. Calls are sync but fast; fine for a hackathon."""

    def __init__(self, path: str):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.execute("PRAGMA journal_mode=WAL")

    async def _fetch(self, sql, params=()):
        return self.conn.execute(sql, params).fetchall()

    async def _exec(self, sql, params=()):
        self.conn.execute(sql, params)
        self.conn.commit()

    async def close(self) -> None:
        self.conn.close()


class PostgresStore(_SQLStore):
    """One short connection per query: simple and safe with the Supabase pooler.

    For more traffic, swap in psycopg_pool.AsyncConnectionPool.
    """

    def __init__(self, url: str):
        self.url = url

    async def _connect(self):
        import psycopg

        # prepare_threshold=None: the transaction pooler does not support prepared statements
        return await psycopg.AsyncConnection.connect(self.url, autocommit=True, prepare_threshold=None)

    async def _fetch(self, sql, params=()):
        async with await self._connect() as conn:
            cur = await conn.execute(sql.replace("?", "%s"), params)
            return await cur.fetchall()

    async def _exec(self, sql, params=()):
        async with await self._connect() as conn:
            await conn.execute(sql.replace("?", "%s"), params)


def make_store(settings: Settings) -> ChatStore:
    """Pick the store from settings. SQL stores need `await store.init()` (done at app startup)."""
    if settings.database_url:
        return PostgresStore(settings.database_url)
    if settings.sqlite_path:
        return SQLiteStore(settings.sqlite_path)
    return MemoryStore()
