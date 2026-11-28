"""Postgres + PostGIS store for the pre-dado (Supabase works). Tables in db/schema.sql.

Only rows written by this pipeline (`versao_pipeline` starting with "pre-dado") are listed
and updated, so data other teams loaded into `ocorrencias` is never touched.
"""

import asyncio
import json
from datetime import date, datetime
from pathlib import Path

from app.pre_dado.db.store import Caixa
from app.pre_dado.models import Captura, EventoSinal, Ocorrencia

SCHEMA_SQL = Path(__file__).with_name("schema.sql")


def _naive(value):
    """timestamptz comes back tz-aware (UTC, see init); the pipeline compares naive datetimes."""
    if isinstance(value, datetime) and value.tzinfo is not None:
        return value.replace(tzinfo=None)
    return value
PIPELINE_PREFIX = "pre-dado"

# Column order of `ocorrencias`, without `geom` (derived from lon/lat on write).
COLUNAS = [
    "id", "status", "subtipo_id", "subtipo", "categoria", "orgao_sugerido", "chamado_id", "protocolo_1746",
    "lat", "lon", "raio_m", "logradouro", "bairro", "ap", "passagens_total", "passagens_com_sinal",
    "passagens_com_accel", "passagens_com_camera", "passagens_sem_sinal_desde_reparo", "veiculos_distintos",
    "linhas_distintas", "velocidade_media_kmh", "confianca_visao", "intensidade_sinal_g", "score", "motivo",
    "evidencias", "imagem_principal_url", "primeira_vez_em", "ultima_vez_em", "ultima_passagem_em", "simulado",
    "versao_pipeline",
]
# The pos-dado owns these; an update from the pre-dado must not overwrite them.
SO_DO_POS_DADO = {"chamado_id", "protocolo_1746"}
PONTO = "ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography"


def _valor(coluna: str, oc: Ocorrencia):
    value = getattr(oc, coluna)
    return json.dumps(value, ensure_ascii=False) if coluna == "evidencias" else value


class PostgresPreDadoStore:
    def __init__(self, url: str):
        self.url = url
        self._conn = None
        self._lock = asyncio.Lock()

    async def init(self) -> None:
        import psycopg

        # prepare_threshold=None: the Supabase pooler (transaction mode) has no prepared statements.
        self._conn = await psycopg.AsyncConnection.connect(self.url, autocommit=True, prepare_threshold=None)
        # The pipeline uses naive datetimes. Pin the session to UTC so a naive value written to a
        # timestamptz column comes back as the same wall-clock time (see _naive), whatever the
        # server's default TimeZone is (Supabase and Railway differ).
        await self._conn.execute("SET TIME ZONE 'UTC'")
        async with self._lock:
            await self._conn.execute(SCHEMA_SQL.read_text(encoding="utf-8"))

    async def close(self) -> None:
        if self._conn is not None:
            await self._conn.close()

    async def _all(self, sql: str, params: tuple = ()) -> list[tuple]:
        async with self._lock:
            cur = await self._conn.execute(sql, params)
            return [tuple(_naive(v) for v in row) for row in await cur.fetchall()]

    async def _run(self, sql: str, params: tuple = ()) -> None:
        async with self._lock:
            await self._conn.execute(sql, params)

    async def proximo_id(self) -> str:
        rows = await self._all(
            "SELECT coalesce(max(substring(id from 4)::int), 0) + 1 FROM ocorrencias WHERE id ~ '^OC-[0-9]+$'"
        )
        return f"OC-{rows[0][0]:04d}"

    def _ocorrencia(self, row: tuple) -> Ocorrencia:
        data = dict(zip(COLUNAS, row))
        if isinstance(data["evidencias"], str):
            data["evidencias"] = json.loads(data["evidencias"])
        if not isinstance(data["evidencias"], dict):
            data["evidencias"] = {}
        return Ocorrencia.model_validate(data)

    async def listar_ocorrencias(self, caixa: Caixa | None = None) -> list[Ocorrencia]:
        sql = f"SELECT {', '.join(COLUNAS)} FROM ocorrencias WHERE versao_pipeline LIKE %s"
        params: list = [PIPELINE_PREFIX + "%"]
        if caixa:
            sql += " AND lat BETWEEN %s AND %s AND lon BETWEEN %s AND %s"
            params += [caixa[0], caixa[2], caixa[1], caixa[3]]
        return [self._ocorrencia(r) for r in await self._all(sql + " ORDER BY id", tuple(params))]

    async def obter_ocorrencia(self, id_ocorrencia: str) -> Ocorrencia | None:
        rows = await self._all(f"SELECT {', '.join(COLUNAS)} FROM ocorrencias WHERE id = %s", (id_ocorrencia,))
        return self._ocorrencia(rows[0]) if rows else None

    async def salvar_ocorrencia(self, oc: Ocorrencia) -> None:
        marcas = ", ".join("%s::status_ocorrencia" if c == "status" else "%s::jsonb" if c == "evidencias" else "%s"
                           for c in COLUNAS)
        atualiza = ", ".join(f"{c} = EXCLUDED.{c}" for c in COLUNAS if c != "id" and c not in SO_DO_POS_DADO)
        await self._run(
            f"INSERT INTO ocorrencias ({', '.join(COLUNAS)}, geom) VALUES ({marcas}, {PONTO}) "
            f"ON CONFLICT (id) DO UPDATE SET {atualiza}, geom = EXCLUDED.geom",
            (*(_valor(c, oc) for c in COLUNAS), oc.lon, oc.lat),
        )

    async def vincular_chamado(self, id_ocorrencia: str, chamado_id: str, protocolo_1746: str) -> None:
        """Written by the pos-dado only: salvar_ocorrencia never overwrites these two columns."""
        await self._run("UPDATE ocorrencias SET chamado_id = %s, protocolo_1746 = %s WHERE id = %s",
                        (chamado_id, protocolo_1746, id_ocorrencia))

    async def salvar_historico(self, oc: Ocorrencia, data_referencia: date) -> None:
        await self._run(
            "INSERT INTO ocorrencias_historico (ocorrencia_id, data_referencia, status, passagens_total, "
            "passagens_com_sinal, score) VALUES (%s, %s, %s::status_ocorrencia, %s, %s, %s) "
            "ON CONFLICT (ocorrencia_id, data_referencia) DO UPDATE SET status = EXCLUDED.status, "
            "passagens_total = EXCLUDED.passagens_total, passagens_com_sinal = EXCLUDED.passagens_com_sinal, "
            "score = EXCLUDED.score",
            (oc.id, data_referencia, oc.status, oc.passagens_total, oc.passagens_com_sinal, oc.score),
        )

    async def listar_historico(self, id_ocorrencia: str) -> list[dict]:
        rows = await self._all(
            "SELECT ocorrencia_id, data_referencia, status, passagens_total, passagens_com_sinal, score "
            "FROM ocorrencias_historico WHERE ocorrencia_id = %s ORDER BY data_referencia", (id_ocorrencia,))
        keys = ["ocorrencia_id", "data_referencia", "status", "passagens_total", "passagens_com_sinal", "score"]
        return [{**dict(zip(keys, r)), "data_referencia": r[1].isoformat()} for r in rows]

    async def salvar_capturas(self, capturas: list[Captura]) -> None:
        for c in capturas:
            await self._run(
                "INSERT INTO capturas (id_captura, id_viagem, id_veiculo, id_linha, captura_datahora, latitude, "
                "longitude, posicao_m, velocidade_kmh, camera_tipo, imagem_url, imagem_credito, deteccoes, "
                f"motivo_analise, simulado_indicador, geom) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s,%s,{PONTO}) "
                "ON CONFLICT (id_captura) DO NOTHING",
                (c.id_captura, c.id_viagem, c.id_veiculo, c.id_linha, c.captura_datahora, c.latitude, c.longitude,
                 c.posicao_m, c.velocidade_kmh, c.camera_tipo, c.imagem_url, c.imagem_credito,
                 json.dumps([d.model_dump() for d in c.deteccoes], ensure_ascii=False), c.motivo_analise,
                 c.simulado_indicador, c.longitude, c.latitude),
            )

    async def obter_captura(self, id_captura: str) -> Captura | None:
        cols = ["id_captura", "id_viagem", "id_veiculo", "id_linha", "captura_datahora", "latitude", "longitude",
                "posicao_m", "velocidade_kmh", "camera_tipo", "imagem_url", "imagem_credito", "deteccoes",
                "motivo_analise", "simulado_indicador"]
        rows = await self._all(f"SELECT {', '.join(cols)} FROM capturas WHERE id_captura = %s", (id_captura,))
        if not rows:
            return None
        data = dict(zip(cols, rows[0]))
        if isinstance(data["deteccoes"], str):
            data["deteccoes"] = json.loads(data["deteccoes"])
        data["motivo_analise"] = data["motivo_analise"] or ""
        return Captura.model_validate(data)

    async def salvar_eventos(self, eventos: list[EventoSinal]) -> None:
        for e in eventos:
            await self._run(
                "INSERT INTO eventos_sinal (id_evento, id_viagem, id_veiculo, id_linha, evento_datahora, latitude, "
                "longitude, posicao_m, velocidade_kmh, evento_tipo, intensidade_valor, janela_serie, "
                f"simulado_indicador, geom) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::evento_sinal_tipo,%s,%s::jsonb,%s,{PONTO}) "
                "ON CONFLICT (id_evento) DO NOTHING",
                (e.id_evento, e.id_viagem, e.id_veiculo, e.id_linha, e.evento_datahora, e.latitude, e.longitude,
                 e.posicao_m, e.velocidade_kmh, e.evento_tipo, e.intensidade_valor,
                 json.dumps(e.janela_serie, ensure_ascii=False), e.simulado_indicador, e.longitude, e.latitude),
            )

    async def obter_evento(self, id_evento: str) -> EventoSinal | None:
        cols = ["id_evento", "id_viagem", "id_veiculo", "id_linha", "evento_datahora", "latitude", "longitude",
                "posicao_m", "velocidade_kmh", "evento_tipo", "intensidade_valor", "janela_serie",
                "simulado_indicador"]
        rows = await self._all(f"SELECT {', '.join(cols)} FROM eventos_sinal WHERE id_evento = %s", (id_evento,))
        if not rows:
            return None
        data = dict(zip(cols, rows[0]))
        if isinstance(data["janela_serie"], str):
            data["janela_serie"] = json.loads(data["janela_serie"])
        data["janela_serie"] = data["janela_serie"] or []
        return EventoSinal.model_validate(data)

    async def limpar(self) -> None:
        """Remove only what this pipeline simulated; rows from other sources stay."""
        mine = "versao_pipeline LIKE %s AND simulado"
        await self._run(f"DELETE FROM ocorrencias_historico WHERE ocorrencia_id IN (SELECT id FROM ocorrencias WHERE {mine})",
                        (PIPELINE_PREFIX + "%",))
        await self._run(f"DELETE FROM ocorrencias WHERE {mine}", (PIPELINE_PREFIX + "%",))
        await self._run("DELETE FROM capturas WHERE simulado_indicador AND id_captura LIKE 'CAP-SIM-%%'")
        await self._run("DELETE FROM eventos_sinal WHERE simulado_indicador AND "
                        "(id_evento LIKE 'EVS-SIM-%%' OR id_viagem = 'dia')")
