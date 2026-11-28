"""Human check of what the perception agent saw (tela "Na rua").

A person looks at the frames and the accelerometer stretch the agent used and says whether the problem is
really there. The verdict is recorded inside the row itself (``evidencias["revisoes_humanas"]``), so it needs
no new column and travels with the row to the pos-dado:

- ``tem_problema``: the person confirms. The status does not change.
- ``sem_problema``: the agent was wrong. The row becomes ``descartada`` (the pos-dado ignores it) and the
  reason is appended to ``motivo`` so anyone reading the row sees who overruled the agent and why.
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.pre_dado.db.store import PreDadoStore
from app.pre_dado.models import Ocorrencia

Veredito = Literal["tem_problema", "sem_problema"]


class Revisao(BaseModel):
    veredito: Veredito
    quem: str = Field(default="operador", max_length=80)
    nota: str = Field(default="", max_length=500)


class RevisaoNaoPermitida(ValueError):
    pass


async def registrar_revisao(store: PreDadoStore, id_ocorrencia: str, revisao: Revisao,
                            agora: datetime | None = None) -> Ocorrencia | None:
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
