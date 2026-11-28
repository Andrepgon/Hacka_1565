"""Conferência humana do que o agente de percepção viu (tela "Na rua").

Uma pessoa olha os quadros e o trecho do acelerômetro que o agente usou e diz se o problema existe
mesmo. O veredito fica dentro da própria linha (``evidencias["revisoes_humanas"]``), então não precisa
de coluna nova e vai junto com a linha para o pós-dado:

- ``tem_problema``: a pessoa confirma. O status não muda, inclusive quando a linha já está
  ``descartada``.
- ``sem_problema``: o agente errou. A linha vira ``descartada`` (o pós-dado a ignora) e o motivo é
  acrescentado a ``motivo``, para quem ler a linha ver quem desautorizou o agente e por quê. Uma linha
  que já virou chamado não pode ser descartada por aqui.

Cada chamada acrescenta uma revisão; revisões repetidas na mesma linha são aceitas.
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.pre_dado.db.store import PreDadoStore
from app.pre_dado.models import Ocorrencia

Veredito = Literal["tem_problema", "sem_problema"]


class Revisao(BaseModel):
    """Corpo do POST de revisão que a tela "Na rua" envia.

    Attributes:
        veredito: "tem_problema" confirma o problema; "sem_problema" descarta a linha.
        quem: nome de quem revisou, até 80 caracteres; vazio vira "operador".
        nota: comentário livre, até 500 caracteres; entra no `motivo` quando não é vazio.
    """

    veredito: Veredito
    quem: str = Field(default="operador", max_length=80)
    nota: str = Field(default="", max_length=500)


class RevisaoNaoPermitida(ValueError):
    """A revisão pediu para descartar uma ocorrência que já virou chamado (a API responde 409)."""

    pass


async def registrar_revisao(store: PreDadoStore, id_ocorrencia: str, revisao: Revisao,
                            agora: datetime | None = None) -> Ocorrencia | None:
    """Registra a revisão humana na ocorrência, grava no store e devolve a linha atualizada.

    Acrescenta em ``evidencias["revisoes_humanas"]`` um registro com veredito, quem, nota,
    ``revisao_datahora`` e ``status_antes``, e acrescenta ao ``motivo`` o texto
    "Revisão humana (quem, dd/mm HH:MM): ...". Com "sem_problema", também muda o status para
    ``descartada``; com "tem_problema", o status fica como estava.

    Args:
        store: store do pré-dado onde a ocorrência está.
        id_ocorrencia: id da ocorrência revisada.
        revisao: o veredito, quem revisou e a nota.
        agora: momento da revisão. Sem ele, usa ``datetime.now()``: a hora local do servidor, sem
            fuso, sem os microssegundos.

    Returns:
        A ocorrência já gravada com a revisão, ou None se o id não existe no store.

    Raises:
        RevisaoNaoPermitida: o veredito é "sem_problema" e a ocorrência já tem ``chamado_id``.
    """
    oc = await store.obter_ocorrencia(id_ocorrencia)
    if oc is None:
        return None
    quando = (agora or datetime.now()).replace(microsecond=0)
    quem = revisao.quem.strip() or "operador"
    nota = revisao.nota.strip()
    registro = {"veredito": revisao.veredito, "quem": quem, "nota": nota, "revisao_datahora": quando.isoformat(),
                "status_antes": oc.status}
    evidencias = dict(oc.evidencias or {})
    evidencias["revisoes_humanas"] = [*evidencias.get("revisoes_humanas", []), registro]
    mudancas: dict = {"evidencias": evidencias}
    if revisao.veredito == "sem_problema":
        if oc.chamado_id:
            raise RevisaoNaoPermitida(
                f"{oc.id} já virou o chamado {oc.chamado_id}: descarte pelo chamado, na tela Chamados")
        mudancas["status"] = "descartada"
        mudancas["motivo"] = (f"{oc.motivo} · Revisão humana ({quem}, {quando:%d/%m %H:%M}): sem problema, "
                              f"o agente errou{': ' + nota if nota else ''}.")
    else:
        mudancas["motivo"] = (f"{oc.motivo} · Revisão humana ({quem}, {quando:%d/%m %H:%M}): problema confirmado"
                              f"{': ' + nota if nota else ''}.")
    novo = oc.model_copy(update=mudancas)
    await store.salvar_ocorrencia(novo)
    return novo
