"""Where the pre-dado writes: ocorrencias, their daily history, capturas and eventos_sinal.

`MemoryPreDadoStore` runs with no configuration (tests, LLM_FAKE demo). The Postgres store
is in db/postgres.py and follows the contract tables. Only the pre-dado writes here.
"""

from datetime import date
from typing import Protocol

from app.pre_dado.models import Captura, EventoSinal, Ocorrencia


Caixa = tuple[float, float, float, float]  # min_lat, min_lon, max_lat, max_lon


class PreDadoStore(Protocol):
    async def init(self) -> None: ...
    async def close(self) -> None: ...
    async def proximo_id(self) -> str: ...
    async def listar_ocorrencias(self, caixa: Caixa | None = None) -> list[Ocorrencia]: ...
    async def obter_ocorrencia(self, id_ocorrencia: str) -> Ocorrencia | None: ...
    async def salvar_ocorrencia(self, oc: Ocorrencia) -> None: ...
    async def vincular_chamado(self, id_ocorrencia: str, chamado_id: str, protocolo_1746: str) -> None: ...
    async def salvar_historico(self, oc: Ocorrencia, data_referencia: date) -> None: ...
    async def listar_historico(self, id_ocorrencia: str) -> list[dict]: ...
    async def salvar_capturas(self, capturas: list[Captura]) -> None: ...
    async def obter_captura(self, id_captura: str) -> Captura | None: ...
    async def salvar_eventos(self, eventos: list[EventoSinal]) -> None: ...
    async def obter_evento(self, id_evento: str) -> EventoSinal | None: ...
    async def limpar(self) -> None: ...


def dentro(oc: Ocorrencia, caixa: Caixa | None) -> bool:
    return caixa is None or (caixa[0] <= oc.lat <= caixa[2] and caixa[1] <= oc.lon <= caixa[3])


def linha_historico(oc: Ocorrencia, data_referencia: date) -> dict:
    return {
        "ocorrencia_id": oc.id, "data_referencia": data_referencia.isoformat(), "status": oc.status,
        "passagens_total": oc.passagens_total, "passagens_com_sinal": oc.passagens_com_sinal, "score": oc.score,
    }


class MemoryPreDadoStore:
    def __init__(self) -> None:
        self._ocorrencias: dict[str, Ocorrencia] = {}
        self._historico: dict[tuple[str, str], dict] = {}
        self._capturas: dict[str, Captura] = {}
        self._eventos: dict[str, EventoSinal] = {}
        self._seq = 0

    async def init(self) -> None:
        return None

    async def close(self) -> None:
        return None

    async def proximo_id(self) -> str:
        self._seq += 1
        return f"OC-{self._seq:04d}"

    async def listar_ocorrencias(self, caixa: Caixa | None = None) -> list[Ocorrencia]:
        return [o.model_copy(deep=True) for o in self._ocorrencias.values() if dentro(o, caixa)]

    async def obter_ocorrencia(self, id_ocorrencia: str) -> Ocorrencia | None:
        oc = self._ocorrencias.get(id_ocorrencia)
        return oc.model_copy(deep=True) if oc else None

    async def salvar_ocorrencia(self, oc: Ocorrencia) -> None:
        self._ocorrencias[oc.id] = oc.model_copy(deep=True)

    async def vincular_chamado(self, id_ocorrencia: str, chamado_id: str, protocolo_1746: str) -> None:
        """Written by the pos-dado only (the two ticket columns of the contract)."""
        oc = self._ocorrencias.get(id_ocorrencia)
        if oc is not None:
            oc.chamado_id, oc.protocolo_1746 = chamado_id, protocolo_1746

    async def salvar_historico(self, oc: Ocorrencia, data_referencia: date) -> None:
        self._historico[(oc.id, data_referencia.isoformat())] = linha_historico(oc, data_referencia)

    async def listar_historico(self, id_ocorrencia: str) -> list[dict]:
        return sorted((h for (oid, _), h in self._historico.items() if oid == id_ocorrencia),
                      key=lambda h: h["data_referencia"])

    async def salvar_capturas(self, capturas: list[Captura]) -> None:
        self._capturas.update({c.id_captura: c for c in capturas})

    async def obter_captura(self, id_captura: str) -> Captura | None:
        return self._capturas.get(id_captura)

    async def salvar_eventos(self, eventos: list[EventoSinal]) -> None:
        self._eventos.update({e.id_evento: e for e in eventos})

    async def obter_evento(self, id_evento: str) -> EventoSinal | None:
        return self._eventos.get(id_evento)

    async def limpar(self) -> None:
        self.__init__()
