"""Protocolos da Prefeitura do Rio: para cada tipo de problema, o serviço oficial, o órgão e o prazo.

Isto é REGRA, não inferência: nenhum LLM decide órgão ou prazo. A fonte é a Carta de Serviços
(API pública `services.pref.rio/catalogo`, consultada em 28/11/2026) e, quando ela não traz o serviço,
o artigo do 1746. Cada linha de `data/protocolos_prefeitura.csv` guarda a URL de onde veio; a resposta
bruta da consulta fica em `data/fontes/carta_de_servicos_2026-11-28.json`.

Use `protocolo(rotulo_ou_subtipo)` para consultar e `prazo_final(protocolo, inicio)` para a data limite.
Um rótulo sem linha na tabela levanta `ProtocoloDesconhecido`, para o código nunca chutar um órgão.
`via_especial(logradouro)` reconhece as vias concedidas, em que a Prefeitura não executa o reparo.

Limites declarados (Olho na Pista/Arquitetura/Protocolos da Prefeitura.md): dias e horas úteis não
descontam feriados, e os prazos podem mudar na Carta de Serviços.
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
    """Uma linha de `data/protocolos_prefeitura.csv`: o serviço oficial, o órgão e o prazo de um rótulo.

    Attributes:
        rotulo: Rótulo do problema no catálogo fechado do pré-dado (ex.: "buraco").
        subtipo_id: Id do subtipo no catálogo (ex.: 14 para buraco).
        servico_oficial: Nome do serviço na Carta de Serviços (ou no artigo do 1746).
        orgao: Sigla do órgão (ex.: SECONSERVA).
        orgao_nome: Nome por extenso do órgão.
        prazo_valor: Quantidade do prazo; None quando a unidade é "sem_prazo".
        prazo_unidade: Unidade do prazo: dias úteis, dias corridos, horas corridas, horas úteis ou sem prazo.
        fonte_url: URL de onde a linha veio (sempre https).
        consultado_em: Data da consulta à fonte, como está no CSV.
        observacao: Nota livre da linha; vazia quando não há.
    """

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
        """Devolve o prazo por extenso (ex.: "6 dias úteis", "24 horas") ou o texto de sem prazo fixo."""
        if self.prazo_unidade == "sem_prazo" or self.prazo_valor is None:
            return "sem prazo fixo (emergência acompanhada pelo órgão)"
        nomes = {"dias_uteis": "dias úteis", "dias_corridos": "dias corridos",
                 "horas_corridas": "horas", "horas_uteis": "horas úteis"}
        return f"{self.prazo_valor} {nomes[self.prazo_unidade]}"

    @property
    def prazo_dias_uteis(self) -> int | None:
        """Devolve o prazo em dias úteis, ou None quando a unidade do prazo é outra.

        Atende quem só entende dias úteis: o pós-dado grava este valor em `Jurisdicao.prazo_dias_uteis` e
        no chamado. Prazos em horas ou em dias corridos (ex.: lixo_na_via, 24 horas) ficam com None aqui;
        `prazo_texto` traz o prazo de qualquer unidade.
        """
        return self.prazo_valor if self.prazo_unidade == "dias_uteis" else None


class ProtocoloDesconhecido(LookupError):
    """Não há protocolo para o rótulo ou subtipo pedido; quem chama não pode chutar um órgão."""


@lru_cache
def carregar() -> dict[str, Protocolo]:
    """Lê `data/protocolos_prefeitura.csv` uma vez e devolve os protocolos por rótulo (cache).

    Returns:
        Dicionário `rotulo -> Protocolo`, na ordem das linhas do CSV.

    Raises:
        ValueError: Linha com unidade de prazo fora de `UNIDADES`, com valor e unidade que não combinam
            (valor vazio só com "sem_prazo") ou com `fonte_url` que não começa com https://.
    """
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
    """Devolve o protocolo oficial de um rótulo ou de um id de subtipo.

    Args:
        chave: Rótulo do catálogo ("buraco") ou id do subtipo (14).

    Returns:
        O protocolo da linha correspondente do CSV.

    Raises:
        ProtocoloDesconhecido: Nenhuma linha tem esse rótulo ou esse id.
    """
    tabela = carregar()
    if isinstance(chave, int):
        for p in tabela.values():
            if p.subtipo_id == chave:
                return p
    elif chave in tabela:
        return tabela[chave]
    raise ProtocoloDesconhecido(f"sem protocolo para {chave!r}")


def _somar_dias_uteis(inicio: datetime, dias: int) -> datetime:
    """Devolve `inicio` mais `dias` dias de segunda a sexta, mantendo a hora (feriados não são descontados)."""
    d, n = inicio, 0
    while n < dias:
        d += timedelta(days=1)
        if d.weekday() < 5:
            n += 1
    return d


def _somar_horas_uteis(inicio: datetime, horas: int) -> datetime:
    """Devolve `inicio` mais `horas` horas cheias contadas só de segunda a sexta.

    Não há janela de expediente nem desconto de feriados (simplificação declarada). Nenhuma linha atual do
    CSV usa a unidade "horas_uteis".
    """
    d, n = inicio, 0
    while n < horas:
        d += timedelta(hours=1)
        if d.weekday() < 5:
            n += 1
    return d


def prazo_final(p: Protocolo, inicio: datetime) -> datetime | None:
    """Calcula a data limite de um chamado aberto em `inicio`, segundo a unidade do prazo do protocolo.

    Feriados não são descontados (limite declarado no README).

    Args:
        p: Protocolo do rótulo da ocorrência.
        inicio: Momento de abertura do chamado.

    Returns:
        A data limite, ou None quando o protocolo não tem prazo fixo.
    """
    if p.prazo_unidade == "sem_prazo" or p.prazo_valor is None:
        return None
    if p.prazo_unidade == "dias_uteis":
        return _somar_dias_uteis(inicio, p.prazo_valor)
    if p.prazo_unidade == "dias_corridos":
        return inicio + timedelta(days=p.prazo_valor)
    if p.prazo_unidade == "horas_corridas":
        return inicio + timedelta(hours=p.prazo_valor)
    return _somar_horas_uteis(inicio, p.prazo_valor)


# Vias em que a Prefeitura não executa o reparo (nota do cofre "Órgãos por tema"). Cada item é
# (trechos do nome do logradouro, responsável, nota). O casamento é pelo nome oficial da rua.
# No pós-dado, o órgão do chamado vira o responsável daqui e o serviço continua o do protocolo do subtipo.
# Na nota do cofre, a Transolímpica com a ViaRio está marcada "A confirmar".
VIAS_ESPECIAIS: tuple[tuple[tuple[str, ...], str, str], ...] = (
    (("linha amarela", "carlos lacerda"), "LAMSA (fiscalização: SMCG)",
     "Linha Amarela: concessão da Lamsa; a Prefeitura fiscaliza pelo serviço 'Fiscalização da manutenção da "
     "pavimentação da Linha Amarela' (SMCG, 10 dias corridos)"),
    (("presidente dutra",), "RIOSP (ANTT)", "Via Dutra (BR-116): concessão federal da RioSP, fora do 1746"),
    (("transolimpica", "transolímpica"), "VIARIO", "Transolímpica: concessão da ViaRio"),
)


def via_especial(logradouro: str | None) -> tuple[str, str] | None:
    """Diz se o logradouro é uma via concedida de `VIAS_ESPECIAIS` e quem responde por ela.

    Compara em minúsculas, procurando cada trecho de nome dentro do logradouro.

    Args:
        logradouro: Nome da rua da ocorrência; None ou vazio nunca casa.

    Returns:
        A tupla (responsável, nota) da primeira via que casar, ou None.
    """
    via = (logradouro or "").lower()
    for nomes, responsavel, nota in VIAS_ESPECIAIS:
        if any(n in via for n in nomes):
            return responsavel, nota
    return None
