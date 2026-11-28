"""Onde o pré-dado grava `ocorrencias`, o histórico diário delas, `capturas` e `eventos_sinal`.

`PreDadoStore` é o contrato comum. `MemoryPreDadoStore` roda sem configuração: nos testes,
sem `DATABASE_URL` e quando o Postgres falha no boot. O store em Postgres fica em
db/postgres.py e segue as tabelas do contrato.

Quem escreve: o agente de percepção grava tudo; a revisão humana (`pre_dado/revisao.py`)
regrava a ocorrência; o pós-dado grava `chamado_id` e `protocolo_1746` por
`vincular_chamado` e muda o status para `em_verificacao` por `salvar_ocorrencia`.
"""

from datetime import date
from typing import Protocol

from app.pre_dado.models import Captura, EventoSinal, Ocorrencia


# Retângulo geográfico em graus: (lat mínima, lon mínima, lat máxima, lon máxima).
Caixa = tuple[float, float, float, float]


class PreDadoStore(Protocol):
    """Contrato do armazenamento do pré-dado, cumprido pela memória e pelo Postgres."""

    async def init(self) -> None:
        """Prepara o armazenamento (no Postgres, conecta e aplica schema.sql)."""
        ...

    async def close(self) -> None:
        """Libera a conexão, quando houver."""
        ...

    async def proximo_id(self) -> str:
        """Devolve o próximo id livre de ocorrência, no formato "OC-0001"."""
        ...

    async def listar_ocorrencias(self, caixa: Caixa | None = None) -> list[Ocorrencia]:
        """Devolve as ocorrências cujo ponto está dentro da caixa (todas, com caixa None).

        O Postgres só devolve as linhas com `versao_pipeline` começando por "pre-dado".
        """
        ...

    async def obter_ocorrencia(self, id_ocorrencia: str) -> Ocorrencia | None:
        """Devolve a ocorrência pelo id, ou None se não existe."""
        ...

    async def salvar_ocorrencia(self, oc: Ocorrencia) -> None:
        """Cria ou substitui a ocorrência pelo id."""
        ...

    async def vincular_chamado(self, id_ocorrencia: str, chamado_id: str, protocolo_1746: str) -> None:
        """Grava na ocorrência o id do chamado e o protocolo do 1746; chamado pelo pós-dado."""
        ...

    async def salvar_historico(self, oc: Ocorrencia, data_referencia: date) -> None:
        """Grava a foto do dia da ocorrência (status, passagens e score); repetir o dia substitui."""
        ...

    async def listar_historico(self, id_ocorrencia: str) -> list[dict]:
        """Devolve as fotos diárias da ocorrência, da data mais antiga para a mais recente."""
        ...

    async def salvar_capturas(self, capturas: list[Captura]) -> None:
        """Grava as capturas analisadas pela visão."""
        ...

    async def obter_captura(self, id_captura: str) -> Captura | None:
        """Devolve a captura pelo id, ou None se não existe."""
        ...

    async def salvar_eventos(self, eventos: list[EventoSinal]) -> None:
        """Grava os eventos de sinal."""
        ...

    async def obter_evento(self, id_evento: str) -> EventoSinal | None:
        """Devolve o evento de sinal pelo id, ou None se não existe."""
        ...

    async def limpar(self) -> None:
        """Apaga os dados para recomeçar a demonstração.

        A memória apaga tudo; o Postgres apaga só o que o pré-dado simulou.
        """
        ...


def dentro(oc: Ocorrencia, caixa: Caixa | None) -> bool:
    """Diz se o ponto da ocorrência está dentro da caixa; sem caixa, devolve True."""
    return caixa is None or (caixa[0] <= oc.lat <= caixa[2] and caixa[1] <= oc.lon <= caixa[3])


def linha_historico(oc: Ocorrencia, data_referencia: date) -> dict:
    """Monta a linha de `ocorrencias_historico` da ocorrência no dia, com a data em ISO."""
    return {
        "ocorrencia_id": oc.id, "data_referencia": data_referencia.isoformat(), "status": oc.status,
        "passagens_total": oc.passagens_total, "passagens_com_sinal": oc.passagens_com_sinal, "score": oc.score,
    }


class MemoryPreDadoStore:
    """Store do pré-dado em dicionários na memória do processo; perde tudo ao reiniciar.

    Ocorrências entram e saem como cópias profundas. Capturas e eventos são guardados e
    devolvidos como o próprio objeto, sem cópia.
    """

    def __init__(self) -> None:
        """Começa vazio, com a sequência de ids em zero."""
        self._ocorrencias: dict[str, Ocorrencia] = {}
        self._historico: dict[tuple[str, str], dict] = {}
        self._capturas: dict[str, Captura] = {}
        self._eventos: dict[str, EventoSinal] = {}
        self._seq = 0

    async def init(self) -> None:
        """Não faz nada: a memória não precisa de preparo."""
        return None

    async def close(self) -> None:
        """Não faz nada: não há conexão."""
        return None

    async def proximo_id(self) -> str:
        """Avança a sequência interna e devolve o id no formato "OC-0001"."""
        self._seq += 1
        return f"OC-{self._seq:04d}"

    async def listar_ocorrencias(self, caixa: Caixa | None = None) -> list[Ocorrencia]:
        """Devolve cópias das ocorrências dentro da caixa, na ordem em que foram criadas."""
        return [o.model_copy(deep=True) for o in self._ocorrencias.values() if dentro(o, caixa)]

    async def obter_ocorrencia(self, id_ocorrencia: str) -> Ocorrencia | None:
        """Devolve uma cópia da ocorrência, ou None se não existe."""
        oc = self._ocorrencias.get(id_ocorrencia)
        return oc.model_copy(deep=True) if oc else None

    async def salvar_ocorrencia(self, oc: Ocorrencia) -> None:
        """Guarda uma cópia da ocorrência, substituindo a anterior de mesmo id por inteiro.

        Diferente do Postgres, aqui `chamado_id` e `protocolo_1746` também são substituídos
        pelos valores da ocorrência recebida.
        """
        self._ocorrencias[oc.id] = oc.model_copy(deep=True)

    async def vincular_chamado(self, id_ocorrencia: str, chamado_id: str, protocolo_1746: str) -> None:
        """Grava as duas colunas do chamado na ocorrência; escrito só pelo pós-dado.

        Um id que não existe é ignorado em silêncio.
        """
        oc = self._ocorrencias.get(id_ocorrencia)
        if oc is not None:
            oc.chamado_id, oc.protocolo_1746 = chamado_id, protocolo_1746

    async def salvar_historico(self, oc: Ocorrencia, data_referencia: date) -> None:
        """Guarda a foto do dia; o mesmo par (ocorrência, dia) substitui a anterior."""
        self._historico[(oc.id, data_referencia.isoformat())] = linha_historico(oc, data_referencia)

    async def listar_historico(self, id_ocorrencia: str) -> list[dict]:
        """Devolve as fotos diárias da ocorrência, ordenadas pela data (ISO)."""
        return sorted((h for (oid, _), h in self._historico.items() if oid == id_ocorrencia),
                      key=lambda h: h["data_referencia"])

    async def salvar_capturas(self, capturas: list[Captura]) -> None:
        """Guarda as capturas pelo id; um id repetido substitui a anterior."""
        self._capturas.update({c.id_captura: c for c in capturas})

    async def obter_captura(self, id_captura: str) -> Captura | None:
        """Devolve a captura guardada (o mesmo objeto, sem cópia), ou None."""
        return self._capturas.get(id_captura)

    async def salvar_eventos(self, eventos: list[EventoSinal]) -> None:
        """Guarda os eventos pelo id; um id repetido substitui o anterior."""
        self._eventos.update({e.id_evento: e for e in eventos})

    async def obter_evento(self, id_evento: str) -> EventoSinal | None:
        """Devolve o evento guardado (o mesmo objeto, sem cópia), ou None."""
        return self._eventos.get(id_evento)

    async def limpar(self) -> None:
        """Apaga tudo e zera a sequência de ids, chamando `__init__` de novo."""
        self.__init__()
