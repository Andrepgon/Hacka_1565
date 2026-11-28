"""Tickets and decisions of the pós-dado.

`MemoryPosDadoStore` keeps everything in dicts (tests, no DATABASE_URL). `PostgresPosDadoStore`
keeps the same dicts as a working copy and writes them through to Postgres after every
operation (`sincronizar`), so a redeploy does not lose the tickets while the pre-dado rows
(already in Postgres) still point at them. Rows are small JSON documents: a few dozen per demo.
"""

import asyncio
import json

from app.pos_dado.models import Chamado, Decisao

SCHEMA = """
CREATE TABLE IF NOT EXISTS pos_dado_chamados (id text PRIMARY KEY, dados jsonb NOT NULL);
CREATE TABLE IF NOT EXISTS pos_dado_decisoes (id text PRIMARY KEY, dados jsonb NOT NULL);
"""


class MemoryPosDadoStore:
    def __init__(self) -> None:
        self._zerar()

    def _zerar(self) -> None:
        self.chamados: dict[str, Chamado] = {}
        self.decisoes: dict[str, Decisao] = {}
        self._n_chamado = 0
        self._n_decisao = 0

    async def init(self) -> None:
        return None

    async def close(self) -> None:
        return None

    async def sincronizar(self) -> None:
        """Persist the working copy (no-op in memory)."""
        return None

    async def limpar(self) -> None:
        self._zerar()

    def proximo_chamado(self) -> tuple[str, str]:
        self._n_chamado += 1
        return f"CH-{self._n_chamado:04d}", f"SIM-1746-{self._n_chamado:06d}"

    def proxima_decisao(self) -> str:
        self._n_decisao += 1
        return f"DEC-{self._n_decisao:04d}"

    def salvar_chamado(self, ch: Chamado) -> None:
        self.chamados[ch.id] = ch

    def salvar_decisao(self, d: Decisao) -> None:
        self.decisoes[d.id] = d

    def decisoes_da_ocorrencia(self, ocorrencia_id: str) -> list[Decisao]:
        return [d for d in self.decisoes.values() if d.ocorrencia_id == ocorrencia_id]

    def chamado_da_ocorrencia(self, ocorrencia_id: str) -> Chamado | None:
        return next((c for c in self.chamados.values() if c.ocorrencia_id == ocorrencia_id), None)


def _numero(ident: str) -> int:
    try:
        return int(ident.rsplit("-", 1)[1])
    except (IndexError, ValueError):
        return 0


class PostgresPosDadoStore(MemoryPosDadoStore):
    def __init__(self, url: str) -> None:
        super().__init__()
        self.url = url
        self._conn = None
        self._lock = asyncio.Lock()

    async def init(self) -> None:
        import psycopg

        # prepare_threshold=None: the Supabase pooler (transaction mode) has no prepared statements.
        self._conn = await psycopg.AsyncConnection.connect(self.url, autocommit=True, prepare_threshold=None)
        async with self._lock:
            await self._conn.execute(SCHEMA)
            cur = await self._conn.execute("SELECT dados FROM pos_dado_chamados")
            for (dados,) in await cur.fetchall():
                ch = Chamado.model_validate(json.loads(dados) if isinstance(dados, str) else dados)
                self.chamados[ch.id] = ch
            cur = await self._conn.execute("SELECT dados FROM pos_dado_decisoes")
            for (dados,) in await cur.fetchall():
                d = Decisao.model_validate(json.loads(dados) if isinstance(dados, str) else dados)
                self.decisoes[d.id] = d
        self._n_chamado = max((_numero(i) for i in self.chamados), default=0)
        self._n_decisao = max((_numero(i) for i in self.decisoes), default=0)

    async def close(self) -> None:
        if self._conn is not None:
            await self._conn.close()

    async def sincronizar(self) -> None:
        async with self._lock:
            async with self._conn.transaction():
                for tabela, itens in (("pos_dado_chamados", self.chamados), ("pos_dado_decisoes", self.decisoes)):
                    for ident, obj in itens.items():
                        await self._conn.execute(
                            f"INSERT INTO {tabela} (id, dados) VALUES (%s, %s::jsonb) "
                            "ON CONFLICT (id) DO UPDATE SET dados = EXCLUDED.dados",
                            (ident, obj.model_dump_json()),
                        )

    async def limpar(self) -> None:
        async with self._lock:
            await self._conn.execute("DELETE FROM pos_dado_chamados; DELETE FROM pos_dado_decisoes;")
        self._zerar()
