"""Onde ficam os chamados e as decisões do pós-dado.

`MemoryPosDadoStore` guarda tudo em dicionários: testes, sem DATABASE_URL, cada sala de
visitante e o substituto quando o Postgres falha no boot (`app/main.py`). `PostgresPosDadoStore`
usa os mesmos dicionários como cópia de trabalho e grava tudo no Postgres depois de cada operação
(`sincronizar`), para um redeploy não perder os chamados enquanto as linhas do pré-dado (já no
Postgres) ainda apontam para eles. Cada linha é um documento JSON pequeno: algumas dezenas por
demonstração.
"""

import asyncio
import json

from app.pos_dado.models import Chamado, Decisao

# Uma tabela por tipo, com o objeto inteiro em JSON na coluna `dados`.
SCHEMA = """
CREATE TABLE IF NOT EXISTS pos_dado_chamados (id text PRIMARY KEY, dados jsonb NOT NULL);
CREATE TABLE IF NOT EXISTS pos_dado_decisoes (id text PRIMARY KEY, dados jsonb NOT NULL);
"""


class MemoryPosDadoStore:
    """Chamados e decisões em memória, com os contadores que geram os próximos ids.

    Quem lê acessa `chamados` e `decisoes` direto e altera os objetos no lugar; a gravação
    durável, quando existe, acontece em `sincronizar`.

    Attributes:
        chamados: id do chamado ("CH-0001") -> chamado, na ordem de criação.
        decisoes: id da decisão ("DEC-0001") -> decisão, na ordem de criação.
    """

    def __init__(self) -> None:
        """Começa vazio, com os contadores em zero."""
        self._zerar()

    def _zerar(self) -> None:
        """Esvazia chamados e decisões e volta os contadores a zero."""
        self.chamados: dict[str, Chamado] = {}
        self.decisoes: dict[str, Decisao] = {}
        self._n_chamado = 0
        self._n_decisao = 0

    async def init(self) -> None:
        """Não faz nada em memória; existe para ter a mesma interface do store do Postgres."""
        return None

    async def close(self) -> None:
        """Não faz nada em memória; existe para ter a mesma interface do store do Postgres."""
        return None

    async def sincronizar(self) -> None:
        """Grava a cópia de trabalho; em memória não faz nada."""
        return None

    async def limpar(self) -> None:
        """Apaga todos os chamados e decisões e zera os contadores."""
        self._zerar()

    def proximo_chamado(self) -> tuple[str, str]:
        """Reserva o próximo número de chamado e devolve (id, protocolo).

        Returns:
            Tupla ("CH-0001", "SIM-1746-000001"), com o mesmo número nos dois. O protocolo
            SIMULADO nunca é um protocolo real do 1746.
        """
        self._n_chamado += 1
        return f"CH-{self._n_chamado:04d}", f"SIM-1746-{self._n_chamado:06d}"

    def proxima_decisao(self) -> str:
        """Reserva o próximo número de decisão e devolve o id no formato "DEC-0001"."""
        self._n_decisao += 1
        return f"DEC-{self._n_decisao:04d}"

    def salvar_chamado(self, ch: Chamado) -> None:
        """Guarda o chamado pelo id, substituindo o que já existir com o mesmo id."""
        self.chamados[ch.id] = ch

    def salvar_decisao(self, d: Decisao) -> None:
        """Guarda a decisão pelo id, substituindo a que já existir com o mesmo id."""
        self.decisoes[d.id] = d

    def decisoes_da_ocorrencia(self, ocorrencia_id: str) -> list[Decisao]:
        """Devolve as decisões da ocorrência na ordem em que foram gravadas, ou lista vazia.

        A última da lista é a mais recente.
        """
        return [d for d in self.decisoes.values() if d.ocorrencia_id == ocorrencia_id]

    def chamado_da_ocorrencia(self, ocorrencia_id: str) -> Chamado | None:
        """Devolve o primeiro chamado criado para a ocorrência, ou None.

        Nenhum código de app/ nem dos testes chama.
        """
        return next((c for c in self.chamados.values() if c.ocorrencia_id == ocorrencia_id), None)


def _numero(ident: str) -> int:
    """Devolve o número depois do último hífen de um id ("CH-0007" -> 7), ou 0 se não houver número."""
    try:
        return int(ident.rsplit("-", 1)[1])
    except (IndexError, ValueError):
        return 0


class PostgresPosDadoStore(MemoryPosDadoStore):
    """Store do pós-dado que guarda a cópia de trabalho em memória e a grava no Postgres.

    Usado quando há DATABASE_URL (`app/main.py`). Tabelas: `pos_dado_chamados` e
    `pos_dado_decisoes`. As operações no banco passam por um lock, uma de cada vez.
    """

    def __init__(self, url: str) -> None:
        """Guarda a URL do banco; a conexão só abre em `init`.

        Args:
            url: URL de conexão do Postgres (DATABASE_URL).
        """
        super().__init__()
        self.url = url
        self._conn = None
        self._lock = asyncio.Lock()

    async def init(self) -> None:
        """Conecta, cria as tabelas se faltarem e carrega chamados e decisões para a memória.

        Os contadores continuam do maior número já gravado, para os ids não se repetirem.

        Raises:
            Exception: qualquer falha de conexão ou de leitura do psycopg; `app/main.py` cai para
                `MemoryPosDadoStore` nesse caso.
        """
        import psycopg

        # prepare_threshold=None: o pooler do Supabase (modo transação) não aceita prepared statements.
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
        """Fecha a conexão com o banco, se ela foi aberta."""
        if self._conn is not None:
            await self._conn.close()

    async def sincronizar(self) -> None:
        """Grava no Postgres todos os chamados e decisões da memória, numa transação só.

        Cada objeto vira uma linha inserida ou atualizada pelo id. Linhas que não estão mais na
        memória não são apagadas aqui (isso é papel de `limpar`).
        """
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
        """Apaga as duas tabelas no Postgres e esvazia a memória."""
        async with self._lock:
            await self._conn.execute("DELETE FROM pos_dado_chamados; DELETE FROM pos_dado_decisoes;")
        self._zerar()
