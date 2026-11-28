"""Protocolos da Prefeitura do Rio: para cada tipo de problema, o serviço oficial, o órgão e o prazo.

Isto é REGRA, não inferência: nenhum LLM decide órgão ou prazo. A fonte é a Carta de Serviços
(API pública `services.pref.rio/catalogo`, consultada em 28/11/2026) e, quando ela não traz o serviço,
o artigo do 1746. Cada linha de `data/protocolos_prefeitura.csv` guarda a URL de onde veio; a resposta
bruta da consulta fica em `data/fontes/carta_de_servicos_2026-11-28.json`.

Use `protocolo(rotulo_ou_subtipo)` para consultar e `prazo_final(protocolo, inicio)` para a data limite.
"""

import csv
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Literal

PROTOCOLOS_CSV = Path(__file__).resolve().parents[1] / "data" / "protocolos_prefeitura.csv"

UnidadePrazo = Literal["dias_uteis", "dias_corridos", "horas_corridas", "horas_uteis", "sem_prazo"]
UNIDADES: tuple[str, ...] = ("dias_uteis", "dias_corridos", "horas_corridas", "horas_uteis", "sem_prazo")


@dataclass(frozen=True)
class Protocolo:
    rotulo: str
    subtipo_id: int
    servico_oficial: str
    orgao: str  # sigla, como a Carta de Serviços usa (SECONSERVA, COMLURB, CET-RIO...)
    orgao_nome: str
    prazo_valor: int | None
    prazo_unidade: UnidadePrazo
    fonte_url: str
    consultado_em: str
    observacao: str = ""

    @property
    def prazo_texto(self) -> str:
        if self.prazo_unidade == "sem_prazo" or self.prazo_valor is None:
            return "sem prazo fixo (emergência acompanhada pelo órgão)"
        nomes = {"dias_uteis": "dias úteis", "dias_corridos": "dias corridos",
                 "horas_corridas": "horas", "horas_uteis": "horas úteis"}
        return f"{self.prazo_valor} {nomes[self.prazo_unidade]}"

    @property
    def prazo_dias_uteis(self) -> int | None:
        """Kept for callers that only understand business days."""
        return self.prazo_valor if self.prazo_unidade == "dias_uteis" else None


class ProtocoloDesconhecido(LookupError):
    """No protocol for this label: the caller must not guess an agency."""


@lru_cache
def carregar() -> dict[str, Protocolo]:
    out: dict[str, Protocolo] = {}
    with PROTOCOLOS_CSV.open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            unidade = row["prazo_unidade"]
            if unidade not in UNIDADES:
                raise ValueError(f"{row['rotulo']}: unidade de prazo inválida {unidade!r}")
            valor = int(row["prazo_valor"]) if row["prazo_valor"] else None
            if (valor is None) != (unidade == "sem_prazo"):
                raise ValueError(f"{row['rotulo']}: prazo_valor e prazo_unidade não combinam")
            if not row["fonte_url"].startswith("https://"):
                raise ValueError(f"{row['rotulo']}: linha sem fonte")
            out[row["rotulo"]] = Protocolo(
                rotulo=row["rotulo"], subtipo_id=int(row["subtipo_id"]), servico_oficial=row["servico_oficial"],
                orgao=row["orgao"], orgao_nome=row["orgao_nome"], prazo_valor=valor, prazo_unidade=unidade,
                fonte_url=row["fonte_url"], consultado_em=row["consultado_em"], observacao=row["observacao"],
            )
    return out


def protocolo(chave: str | int) -> Protocolo:
    """By label ('buraco') or by catalogue subtype id (14)."""
    tabela = carregar()
    if isinstance(chave, int):
        for p in tabela.values():
            if p.subtipo_id == chave:
                return p
    elif chave in tabela:
        return tabela[chave]
    raise ProtocoloDesconhecido(f"sem protocolo para {chave!r}")


def _somar_dias_uteis(inicio: datetime, dias: int) -> datetime:
    d, n = inicio, 0
    while n < dias:
        d += timedelta(days=1)
        if d.weekday() < 5:
            n += 1
    return d


def _somar_horas_uteis(inicio: datetime, horas: int) -> datetime:
    """Business hours counted as whole hours on weekdays (no office-hours window: stated simplification)."""
    d, n = inicio, 0
    while n < horas:
        d += timedelta(hours=1)
        if d.weekday() < 5:
            n += 1
    return d


def prazo_final(p: Protocolo, inicio: datetime) -> datetime | None:
    """Deadline for a ticket opened at `inicio`. Holidays are not discounted (stated in the README)."""
    if p.prazo_unidade == "sem_prazo" or p.prazo_valor is None:
        return None
    if p.prazo_unidade == "dias_uteis":
        return _somar_dias_uteis(inicio, p.prazo_valor)
    if p.prazo_unidade == "dias_corridos":
        return inicio + timedelta(days=p.prazo_valor)
    if p.prazo_unidade == "horas_corridas":
        return inicio + timedelta(hours=p.prazo_valor)
    return _somar_horas_uteis(inicio, p.prazo_valor)


# Roads where the city is not the one that repairs (vault note "Órgãos por tema"). Match on the official
# street name. The ticket still follows the city service that supervises it.
VIAS_ESPECIAIS: tuple[tuple[tuple[str, ...], str, str], ...] = (
    (("linha amarela", "carlos lacerda"), "LAMSA (fiscalização: SMCG)",
     "Linha Amarela: concessão da Lamsa; a Prefeitura fiscaliza pelo serviço 'Fiscalização da manutenção da "
     "pavimentação da Linha Amarela' (SMCG, 10 dias corridos)"),
    (("presidente dutra",), "RIOSP (ANTT)", "Via Dutra (BR-116): concessão federal da RioSP, fora do 1746"),
    (("transolimpica", "transolímpica"), "VIARIO", "Transolímpica: concessão da ViaRio"),
)


def via_especial(logradouro: str | None) -> tuple[str, str] | None:
    via = (logradouro or "").lower()
    for nomes, responsavel, nota in VIAS_ESPECIAIS:
        if any(n in via for n in nomes):
            return responsavel, nota
    return None
