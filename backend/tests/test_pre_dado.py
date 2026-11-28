"""Testa o pré-dado: sensores simulados -> detectores de sinal e de visão -> agente de percepção -> linhas de ocorrências.

Sem rede e sem chave de API: o detector de visão é o simulado, menos no teste que usa o
DetectorModelo com a chamada ao modelo trocada por uma função falsa.
"""

from datetime import date, datetime
from types import SimpleNamespace

import pytest

from app.pre_dado.agente.percepcao import calcular_score
from app.pre_dado.catalogo import ROTULOS, catalogo
from app.pre_dado.db.store import MemoryPreDadoStore
from app.pre_dado.geo import carregar_rota, haversine_m
from app.pre_dado.pipeline import normal_do_mundo, rodar_dia
from app.pre_dado.sinal.detector import detectar_eventos, detectar_semaforos
from app.pre_dado.sim.mundo import ROTA_PADRAO, BancoImagens, carregar_banco, carregar_mundo
from app.pre_dado.sim.viagem import simular_dia, simular_viagem
from app.pre_dado.visao import detector as visao
from app.pre_dado.visao.detector import DetectorModelo, DetectorSimulado, RespostaVisao

DIA = date(2026, 11, 28)


@pytest.fixture(scope="module")
def cena():
    """Carrega uma vez por módulo o mundo padrão, a rota, o banco de imagens e o normal da via, num SimpleNamespace."""
    mundo, rota, banco = carregar_mundo(), carregar_rota(ROTA_PADRAO), carregar_banco()
    return SimpleNamespace(mundo=mundo, rota=rota, banco=banco, normal=normal_do_mundo(mundo, rota, banco))


def _viagem(cena, seed=7, mundo=None):
    """Simula uma viagem do ônibus SIM-001 na linha 867 às 6h de 28/11, com a semente dada (mundo padrão se ``mundo`` for None)."""
    return simular_viagem(mundo or cena.mundo, cena.rota, cena.banco, id_veiculo="SIM-001", id_linha="867",
                          inicio=datetime(2026, 11, 28, 6), seed=seed)


def _eventos(cena, viagem):
    """Roda o detector de sinal na viagem, com as lombadas conhecidas e os semáforos do mundo, e devolve os eventos."""
    return detectar_eventos(
        viagem, cena.normal,
        lombadas_conhecidas_m=[lomb.posicao_m for lomb in cena.mundo.lombadas if lomb.conhecida],
        semaforos_m=[s.posicao_m for s in cena.mundo.semaforos],
    )


async def _dia(cena, store, dia=DIA, seed=1, mundo=None):
    """Roda um dia simulado com o detector de visão simulado, grava em ``store`` e devolve ``(resumo, placar)``."""
    return await rodar_dia(mundo=mundo or cena.mundo, rota=cena.rota, banco=cena.banco,
                           detector=DetectorSimulado(cena.banco), store=store, dia=dia, seed=seed, normal=cena.normal)


def _perto(cena, oc, posicao_m, raio=80):
    """Diz se a ocorrência fica a até ``raio`` metros do ponto da rota a ``posicao_m`` metros do início."""
    lat, lon = cena.rota.ponto(posicao_m)
    return haversine_m(oc.lat, oc.lon, lat, lon) <= raio


# ---------- simulador ----------


def test_trip_is_deterministic_and_frames_carry_no_label(cena):
    """Garante que a mesma semente gera a mesma viagem, outra semente muda as amostras e o quadro da câmera não leva o rótulo do gabarito."""
    a, b = _viagem(cena), _viagem(cena)
    assert a.model_dump() == b.model_dump()
    assert a.amostras != _viagem(cena, seed=8).amostras
    assert set(a.quadros[0].model_dump()) == {"id_quadro", "t", "posicao_m", "latitude", "longitude",
                                              "velocidade_kmh", "imagem"}


# ---------- sinal ----------


def test_signal_finds_potholes_and_ignores_speed_bumps(cena):
    """Garante que o buraco grave a 820 m aparece em pelo menos 9 de 10 viagens (mais por desvio lateral que por impacto) e que nenhum impacto vertical sai abaixo de 15 km/h nem nas lombadas conhecidas."""
    # Buraco grave a 820 m: o motorista vê e desvia; só algumas rodas caem nele. Nos dois casos o
    # sinal marca o lugar: um desvio lateral ou um impacto vertical dentro do erro do GPS.
    def passou_com(tipo: str, seed: int) -> bool:
        """Diz se a viagem da semente ``seed`` teve um evento ``tipo`` a até 20 m do buraco de 820 m."""
        return any(e.evento_tipo == tipo and abs(e.posicao_m - 820) <= 20 for e in _eventos(cena, _viagem(cena, seed=seed)))

    desvios = sum(passou_com("desvio_lateral", s) for s in range(10))
    batidas = sum(passou_com("impacto_vertical", s) for s in range(10))
    assert desvios + batidas >= 9 and desvios > batidas
    for seed in range(10):
        for e in _eventos(cena, _viagem(cena, seed=seed)):
            if e.evento_tipo == "impacto_vertical":
                # Abaixo de 15 km/h o pico é freada, não buraco; lombada também não é impacto.
                assert e.velocidade_kmh >= 15
                assert all(abs(e.posicao_m - known) > 15 for known in (1100, 2600))


def test_ordinary_day_has_almost_no_events(cena):
    """Garante que 6 viagens num mundo sem problemas geram no máximo 12 eventos de sinal e nenhuma lentidão anômala."""
    limpo = cena.mundo.sem_problemas()
    eventos = [e for s in range(6) for e in _eventos(cena, _viagem(cena, seed=100 + s, mundo=limpo))]
    # Só o ruído aleatório do simulador.
    assert len(eventos) <= 12
    assert not [e for e in eventos if e.evento_tipo == "lentidao_anomala"]


def test_dark_traffic_light_is_the_one_where_nobody_stops(cena):
    """Garante que, num dia de 12 viagens, o único semáforo marcado é o de 3100 m (o apagado), como semaforo_sem_parada."""
    frota = simular_dia(cena.mundo, cena.rota, cena.banco, dia=datetime(2026, 11, 28), viagens=12, seed=1)
    semaforos = [s.posicao_m for s in cena.mundo.semaforos]
    eventos = detectar_semaforos(frota, cena.normal, semaforos_m=semaforos, dia=datetime(2026, 11, 28))
    assert [e.posicao_m for e in eventos] == [3100]
    assert eventos[0].evento_tipo == "semaforo_sem_parada"


# ---------- visão ----------


async def test_vision_model_answer_is_validated_and_cached(tmp_path, monkeypatch):
    """Garante que o DetectorModelo manda a imagem como data URL JPEG, guarda em cache a resposta da mesma imagem, devolve lista vazia para arquivo inexistente e que um rótulo fora da lista fechada é recusado."""
    (tmp_path / "foto.jpg").write_bytes(b"\xff\xd8 fake jpeg bytes")
    banco = BancoImagens([{"arquivo": "foto.jpg", "rotulo": "nada"}], pasta=tmp_path)
    calls = []

    async def fake_call_model(role, messages, **kwargs):
        """Substitui call_model: registra o esquema pedido, confere a imagem em base64 e responde "buraco" com 0,91."""
        calls.append(kwargs["schema"])
        image = messages[1].content[1]["image_url"]["url"]
        assert image.startswith("data:image/jpeg;base64,")
        parsed = RespostaVisao.model_validate({"achados": [{"rotulo": "buraco", "confianca": 0.91}]})
        return SimpleNamespace(parsed=parsed)

    monkeypatch.setattr(visao, "call_model", fake_call_model)
    det = DetectorModelo(banco)
    assert [(a.rotulo, a.confianca) for a in await det.detectar("foto.jpg")] == [("buraco", 0.91)]
    await det.detectar("foto.jpg")
    # Mesma imagem, uma chamada só ao modelo.
    assert len(calls) == 1
    assert await det.detectar("nao_existe.jpg") == []
    # Um rótulo fora da lista fechada nunca passa.
    with pytest.raises(ValueError):
        RespostaVisao.model_validate({"achados": [{"rotulo": "pessoa_suspeita", "confianca": 0.9}]})


# ---------- agente de percepção ----------


async def test_day_writes_rows_for_the_hidden_problems(cena):
    """Garante que um dia acha pelo menos 8 dos 9 problemas do gabarito com no máximo 2 alarmes falsos, grava linhas válidas da lista fechada com evidência consultável e não cria linha nas lombadas."""
    store = MemoryPreDadoStore()
    resumo, placar = await _dia(cena, store)
    assert len(placar.encontrados) >= 8 and placar.problemas_no_gabarito == 9
    assert len(placar.alarmes_falsos) <= 2
    subtipos = catalogo()
    ids = [o.id for o in resumo.ocorrencias]
    assert len(ids) == len(set(ids))
    for oc in resumo.ocorrencias:
        assert oc.subtipo_id in subtipos and oc.orgao_sugerido == subtipos[oc.subtipo_id].orgao
        assert 0 <= oc.score <= 1 and oc.status == "nova" and oc.simulado is True
        assert oc.passagens_com_sinal <= oc.passagens_total
        assert oc.motivo and oc.evidencias["capturas"] or oc.evidencias["eventos"]
    # Evidência que o pós-dado pode pedir pelo id.
    buraco = next(o for o in resumo.ocorrencias if o.subtipo_id == ROTULOS["buraco"] and _perto(cena, o, 820))
    assert buraco.score >= 0.7 and buraco.passagens_com_accel >= 7 and buraco.passagens_com_camera >= 1
    assert await store.obter_captura(buraco.evidencias["capturas"][0])
    evento = await store.obter_evento(buraco.evidencias["eventos"][0])
    assert evento.evento_tipo in ("impacto_vertical", "desvio_lateral") and evento.janela_serie
    # Nenhuma linha nas lombadas, conhecidas ou não.
    for oc in resumo.ocorrencias:
        assert not any(_perto(cena, oc, pos, raio=25) for pos in (1100, 2600, 4100)), oc.motivo
    assert any("pedi" in d.mensagem for d in resumo.decisoes)


async def test_changing_the_answer_key_changes_the_rows(cena):
    """Garante que tirar o buraco G1 do gabarito tira a linha de buraco perto de 820 m e baixa o placar para 8 problemas."""
    sem_buraco = cena.mundo.model_copy(update={"problemas": [p for p in cena.mundo.problemas if p.id != "G1"]})
    resumo, placar = await _dia(cena, MemoryPreDadoStore(), mundo=sem_buraco)
    assert placar.problemas_no_gabarito == 8
    assert not [o for o in resumo.ocorrencias if o.subtipo_id == ROTULOS["buraco"] and _perto(cena, o, 820, raio=40)]


async def test_same_problem_keeps_its_id_and_becomes_persistente(cena):
    """Garante que, no 2º dia, as ocorrências fortes do 1º dia mantêm o id, viram persistente, somam passagens e ganham uma linha de histórico por dia."""
    store = MemoryPreDadoStore()
    primeiro, _ = await _dia(cena, store, dia=date(2026, 11, 28), seed=1)
    segundo, _ = await _dia(cena, store, dia=date(2026, 11, 29), seed=2)
    antes = {o.id: o for o in primeiro.ocorrencias if o.score >= 0.7}
    depois = {o.id: o for o in segundo.ocorrencias}
    assert len(antes) >= 5 and set(antes) <= set(depois)
    for oid, oc in antes.items():
        assert depois[oid].status == "persistente"
        assert depois[oid].passagens_total > oc.passagens_total
    historico = await store.listar_historico(next(iter(antes)))
    assert [h["data_referencia"] for h in historico] == ["2026-11-28", "2026-11-29"]


async def test_after_repair_passes_without_signal_mark_it_sumiu(cena):
    """Garante que, depois do reparo, o buraco que sumiu da rua vira sumiu com pelo menos 5 passagens sem sinal, e o tampão que continua lá vira persistente."""
    store = MemoryPreDadoStore()
    primeiro, _ = await _dia(cena, store)
    buraco = next(o for o in primeiro.ocorrencias if o.subtipo_id == ROTULOS["buraco"] and _perto(cena, o, 820))
    tampao = next(o for o in primeiro.ocorrencias if o.subtipo_id == ROTULOS["tampao_bueiro"])
    # O pós-dado diz que os dois foram consertados.
    for oc in (buraco, tampao):
        oc.status = "em_verificacao"
        await store.salvar_ocorrencia(oc)
    # No dia seguinte: o buraco foi consertado de verdade, o tampão não.
    consertado = cena.mundo.model_copy(update={"problemas": [p for p in cena.mundo.problemas if p.id != "G1"]})
    await _dia(cena, store, dia=date(2026, 11, 29), seed=2, mundo=consertado)
    assert (await store.obter_ocorrencia(buraco.id)).status == "sumiu"
    assert (await store.obter_ocorrencia(buraco.id)).passagens_sem_sinal_desde_reparo >= 5
    assert (await store.obter_ocorrencia(tampao.id)).status == "persistente"


def test_score_follows_the_contract_formula():
    """Garante que o score segue a fórmula do contrato pré → pós (0,35 da fração de passagens com sinal, ônibus, linhas e visão) e dá 0 sem passagens."""
    assert calcular_score(7, 9, 6, 3, 0.82) == pytest.approx(0.35 * 7 / 9 + 0.25 + 0.15 + 0.25 * 0.82, abs=1e-3)
    assert calcular_score(0, 0, 0, 0, None) == 0


# ---------- API ----------


async def test_api_runs_a_day_and_serves_rows_and_evidence(make_client):
    """Garante que a API /api/pre-dado/* mostra o mundo simulado, roda um dia, serve ocorrências, histórico e capturas, recusa id inexistente, caminho fora da pasta, pedido grande demais e rótulo fora da lista, e que um gabarito vazio dá no máximo uma ocorrência."""
    client, _ = make_client()
    mundo = (await client.get("/api/pre-dado/mundo")).json()
    assert mundo["simulado"] is True and mundo["detector_visao"] == "simulado-v1"
    assert len(mundo["gabarito"]["problemas"]) == 8 and len(mundo["rota"]["pontos"]) > 100

    resp = await client.post("/api/pre-dado/dias", json={"data": "2026-11-28", "seed": 1, "enderecos": False})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["simulado"] is True and len(body["placar"]["encontrados"]) >= 8

    rows = (await client.get("/api/pre-dado/ocorrencias", params={"score_min": 0.7})).json()
    assert rows["total"] >= 5
    oc = rows["ocorrencias"][0]
    detalhe = (await client.get(f"/api/pre-dado/ocorrencias/{oc['id']}")).json()
    assert detalhe["historico"][0]["data_referencia"] == "2026-11-28"
    captura = (await client.get(f"/api/pre-dado/capturas/{oc['evidencias']['capturas'][0]}")).json()
    assert captura["deteccoes"] and captura["simulado_indicador"] is True

    assert (await client.get("/api/pre-dado/ocorrencias/OC-9999")).status_code == 404
    assert (await client.get("/api/pre-dado/imagens/..%2F..%2Fsettings.py")).status_code == 404
    assert (await client.post("/api/pre-dado/dias", json={"viagens": 500})).status_code == 422

    viagem = (await client.get("/api/pre-dado/viagem", params={"seed": 3})).json()
    assert viagem["viagem"]["amostras"] and viagem["normal"]["vertical_p95"]

    # Um rótulo fora da lista fechada é recusado; um gabarito novo muda o resultado.
    ruim = {"problemas": [{"id": "X", "rotulo": "pessoa_suspeita", "posicao_m": 100}]}
    assert (await client.put("/api/pre-dado/mundo", json=ruim)).status_code == 422
    assert (await client.post("/api/pre-dado/reiniciar")).json() == {"ok": True}
    vazio = {"extensao_m": 6000, "problemas": [], "semaforos": mundo_semaforos(mundo), "lombadas": []}
    assert (await client.put("/api/pre-dado/mundo", json=vazio)).status_code == 200
    limpo = (await client.post("/api/pre-dado/dias", json={"data": "2026-11-28", "seed": 1, "enderecos": False})).json()
    assert limpo["placar"]["problemas_no_gabarito"] == 0
    assert len(limpo["resumo"]["ocorrencias"]) <= 1


def mundo_semaforos(mundo: dict) -> list[dict]:
    """Copia as posições dos semáforos do mundo devolvido pela API, todos acesos."""
    return [{"posicao_m": s["posicao_m"], "apagado": False} for s in mundo["semaforos"]]


def test_postgres_store_devolve_datahora_sem_fuso():
    """Garante que ``_naive`` tira o fuso de uma data com fuso UTC, mantém data sem fuso e não mexe em outros valores.

    O timestamptz do Postgres volta com fuso e o pipeline compara datas sem fuso; com Postgres,
    o 2º dia simulado dava erro 500 por isso.
    """
    from datetime import datetime, timezone

    from app.pre_dado.db.postgres import _naive

    assert _naive(datetime(2026, 11, 28, 6, 3, tzinfo=timezone.utc)) == datetime(2026, 11, 28, 6, 3)
    assert _naive(datetime(2026, 11, 28, 6, 3)) == datetime(2026, 11, 28, 6, 3)
    assert _naive("OC-0001") == "OC-0001"
