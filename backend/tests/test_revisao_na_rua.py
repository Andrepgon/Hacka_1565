"""Testa a revisão humana da tela "Na rua": "tem problema" mantém a ocorrência, "sem problema" (o agente errou) a descarta.

Sem rede e sem chave de API."""
from datetime import date, datetime

import pytest

from app.pre_dado.db.store import MemoryPreDadoStore
from app.pre_dado.geo import carregar_rota
from app.pre_dado.pipeline import normal_do_mundo, rodar_dia
from app.pre_dado.revisao import Revisao, RevisaoNaoPermitida, registrar_revisao
from app.pre_dado.sim.mundo import ROTA_PADRAO, carregar_banco, carregar_mundo
from app.pre_dado.visao.detector import DetectorSimulado

AGORA = datetime(2026, 11, 28, 16, 30)


async def _store_com_um_dia():
    """Roda um dia simulado (28/11, semente 1) num store em memória e devolve o store com as ocorrências."""
    mundo, rota, banco = carregar_mundo(), carregar_rota(ROTA_PADRAO), carregar_banco()
    store = MemoryPreDadoStore()
    await store.init()
    await rodar_dia(mundo=mundo, rota=rota, banco=banco, detector=DetectorSimulado(banco), store=store,
                    dia=date(2026, 11, 28), seed=1, normal=normal_do_mundo(mundo, rota, banco))
    return store


@pytest.mark.asyncio
async def test_sem_problema_descarta_e_registra_quem():
    """Garante que "sem problema" descarta a ocorrência, registra veredito, quem e o status anterior nas evidências e põe a nota no motivo."""
    store = await _store_com_um_dia()
    oc = (await store.listar_ocorrencias())[0]
    novo = await registrar_revisao(store, oc.id, Revisao(veredito="sem_problema", quem="jurado", nota="é lombada"),
                                   agora=AGORA)
    assert novo.status == "descartada"
    rev = novo.evidencias["revisoes_humanas"][-1]
    assert rev["veredito"] == "sem_problema" and rev["quem"] == "jurado" and rev["status_antes"] == oc.status
    assert "o agente errou: é lombada" in novo.motivo
    assert (await store.obter_ocorrencia(oc.id)).status == "descartada"


@pytest.mark.asyncio
async def test_tem_problema_mantem_estado():
    """Garante que "tem problema" mantém o status, registra a revisão e acrescenta "problema confirmado" ao motivo."""
    store = await _store_com_um_dia()
    oc = (await store.listar_ocorrencias())[0]
    novo = await registrar_revisao(store, oc.id, Revisao(veredito="tem_problema"), agora=AGORA)
    assert novo.status == oc.status
    assert novo.evidencias["revisoes_humanas"][-1]["veredito"] == "tem_problema"
    assert "problema confirmado" in novo.motivo


@pytest.mark.asyncio
async def test_nao_descarta_o_que_ja_virou_chamado_e_ocorrencia_inexistente():
    """Garante que descartar uma ocorrência já ligada a chamado levanta RevisaoNaoPermitida e que revisar uma ocorrência inexistente devolve None."""
    store = await _store_com_um_dia()
    oc = (await store.listar_ocorrencias())[0]
    await store.vincular_chamado(oc.id, "CH-0001", "SIM-1746-000001")
    with pytest.raises(RevisaoNaoPermitida):
        await registrar_revisao(store, oc.id, Revisao(veredito="sem_problema"), agora=AGORA)
    assert await registrar_revisao(store, "OC-NAO-EXISTE", Revisao(veredito="tem_problema")) is None
