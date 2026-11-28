"""Pre-dado: simulated sensors -> signal and vision detectors -> perception agent -> rows.

No network and no API key: the vision detector is the simulated one, except in the test
that drives DetectorModelo with a stubbed model call.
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
    mundo, rota, banco = carregar_mundo(), carregar_rota(ROTA_PADRAO), carregar_banco()
    return SimpleNamespace(mundo=mundo, rota=rota, banco=banco, normal=normal_do_mundo(mundo, rota, banco))


def _viagem(cena, seed=7, mundo=None):
    return simular_viagem(mundo or cena.mundo, cena.rota, cena.banco, id_veiculo="SIM-001", id_linha="867",
                          inicio=datetime(2026, 11, 28, 6), seed=seed)


def _eventos(cena, viagem):
    return detectar_eventos(
        viagem, cena.normal,
        lombadas_conhecidas_m=[lomb.posicao_m for lomb in cena.mundo.lombadas if lomb.conhecida],
        semaforos_m=[s.posicao_m for s in cena.mundo.semaforos],
    )


async def _dia(cena, store, dia=DIA, seed=1, mundo=None):
    return await rodar_dia(mundo=mundo or cena.mundo, rota=cena.rota, banco=cena.banco,
                           detector=DetectorSimulado(cena.banco), store=store, dia=dia, seed=seed, normal=cena.normal)


def _perto(cena, oc, posicao_m, raio=80):
    lat, lon = cena.rota.ponto(posicao_m)
    return haversine_m(oc.lat, oc.lon, lat, lon) <= raio


# ---------- simulator ----------


def test_trip_is_deterministic_and_frames_carry_no_label(cena):
    a, b = _viagem(cena), _viagem(cena)
    assert a.model_dump() == b.model_dump()
    assert a.amostras != _viagem(cena, seed=8).amostras
    assert set(a.quadros[0].model_dump()) == {"id_quadro", "t", "posicao_m", "latitude", "longitude",
                                              "velocidade_kmh", "imagem"}


# ---------- signal ----------


def test_signal_finds_potholes_and_ignores_speed_bumps(cena):
    # Severe pothole at 820 m: drivers see it and swerve; only some wheels go in. Either way the
    # signal marks the spot: a lateral swerve or a vertical impact within the GPS error.
    def passou_com(tipo: str, seed: int) -> bool:
        return any(e.evento_tipo == tipo and abs(e.posicao_m - 820) <= 20 for e in _eventos(cena, _viagem(cena, seed=seed)))

    desvios = sum(passou_com("desvio_lateral", s) for s in range(10))
    batidas = sum(passou_com("impacto_vertical", s) for s in range(10))
    assert desvios + batidas >= 9 and desvios > batidas
    for seed in range(10):
        for e in _eventos(cena, _viagem(cena, seed=seed)):
            if e.evento_tipo == "impacto_vertical":
                assert e.velocidade_kmh >= 15  # braking or a speed bump is not an impact
                assert all(abs(e.posicao_m - known) > 15 for known in (1100, 2600))


def test_ordinary_day_has_almost_no_events(cena):
    limpo = cena.mundo.sem_problemas()
    eventos = [e for s in range(6) for e in _eventos(cena, _viagem(cena, seed=100 + s, mundo=limpo))]
    assert len(eventos) <= 12  # only the random glitches
    assert not [e for e in eventos if e.evento_tipo == "lentidao_anomala"]


def test_dark_traffic_light_is_the_one_where_nobody_stops(cena):
    frota = simular_dia(cena.mundo, cena.rota, cena.banco, dia=datetime(2026, 11, 28), viagens=12, seed=1)
    semaforos = [s.posicao_m for s in cena.mundo.semaforos]
    eventos = detectar_semaforos(frota, cena.normal, semaforos_m=semaforos, dia=datetime(2026, 11, 28))
    assert [e.posicao_m for e in eventos] == [3100]
    assert eventos[0].evento_tipo == "semaforo_sem_parada"


# ---------- vision ----------


async def test_vision_model_answer_is_validated_and_cached(tmp_path, monkeypatch):
    (tmp_path / "foto.jpg").write_bytes(b"\xff\xd8 fake jpeg bytes")
    banco = BancoImagens([{"arquivo": "foto.jpg", "rotulo": "nada"}], pasta=tmp_path)
    calls = []

    async def fake_call_model(role, messages, **kwargs):
        calls.append(kwargs["schema"])
        image = messages[1].content[1]["image_url"]["url"]
        assert image.startswith("data:image/jpeg;base64,")
        parsed = RespostaVisao.model_validate({"achados": [{"rotulo": "buraco", "confianca": 0.91}]})
        return SimpleNamespace(parsed=parsed)

    monkeypatch.setattr(visao, "call_model", fake_call_model)
    det = DetectorModelo(banco)
    assert [(a.rotulo, a.confianca) for a in await det.detectar("foto.jpg")] == [("buraco", 0.91)]
    await det.detectar("foto.jpg")
    assert len(calls) == 1  # same pixels, one model call
    assert await det.detectar("nao_existe.jpg") == []
    with pytest.raises(ValueError):  # a label outside the closed list never gets through
        RespostaVisao.model_validate({"achados": [{"rotulo": "pessoa_suspeita", "confianca": 0.9}]})


# ---------- perception agent ----------


async def test_day_writes_rows_for_the_hidden_problems(cena):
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
    # Evidence the pos-dado can ask for by id.
    buraco = next(o for o in resumo.ocorrencias if o.subtipo_id == ROTULOS["buraco"] and _perto(cena, o, 820))
    assert buraco.score >= 0.7 and buraco.passagens_com_accel >= 7 and buraco.passagens_com_camera >= 1
    assert await store.obter_captura(buraco.evidencias["capturas"][0])
    evento = await store.obter_evento(buraco.evidencias["eventos"][0])
    assert evento.evento_tipo in ("impacto_vertical", "desvio_lateral") and evento.janela_serie
    # No row for the speed bumps, known or not.
    for oc in resumo.ocorrencias:
        assert not any(_perto(cena, oc, pos, raio=25) for pos in (1100, 2600, 4100)), oc.motivo
    assert any("pedi" in d.mensagem for d in resumo.decisoes)


async def test_changing_the_answer_key_changes_the_rows(cena):
    sem_buraco = cena.mundo.model_copy(update={"problemas": [p for p in cena.mundo.problemas if p.id != "G1"]})
    resumo, placar = await _dia(cena, MemoryPreDadoStore(), mundo=sem_buraco)
    assert placar.problemas_no_gabarito == 8
    assert not [o for o in resumo.ocorrencias if o.subtipo_id == ROTULOS["buraco"] and _perto(cena, o, 820, raio=40)]


async def test_same_problem_keeps_its_id_and_becomes_persistente(cena):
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
    store = MemoryPreDadoStore()
    primeiro, _ = await _dia(cena, store)
    buraco = next(o for o in primeiro.ocorrencias if o.subtipo_id == ROTULOS["buraco"] and _perto(cena, o, 820))
    tampao = next(o for o in primeiro.ocorrencias if o.subtipo_id == ROTULOS["tampao_bueiro"])
    for oc in (buraco, tampao):  # the pos-dado says both were repaired
        oc.status = "em_verificacao"
        await store.salvar_ocorrencia(oc)
    # Next day: the pothole was really fixed, the manhole cover was not.
    consertado = cena.mundo.model_copy(update={"problemas": [p for p in cena.mundo.problemas if p.id != "G1"]})
    await _dia(cena, store, dia=date(2026, 11, 29), seed=2, mundo=consertado)
    assert (await store.obter_ocorrencia(buraco.id)).status == "sumiu"
    assert (await store.obter_ocorrencia(buraco.id)).passagens_sem_sinal_desde_reparo >= 5
    assert (await store.obter_ocorrencia(tampao.id)).status == "persistente"


def test_score_follows_the_contract_formula():
    assert calcular_score(7, 9, 6, 3, 0.82) == pytest.approx(0.35 * 7 / 9 + 0.25 + 0.15 + 0.25 * 0.82, abs=1e-3)
    assert calcular_score(0, 0, 0, 0, None) == 0


# ---------- API ----------


async def test_api_runs_a_day_and_serves_rows_and_evidence(make_client):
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

    # A label outside the closed list is refused; a new answer key changes the result.
    ruim = {"problemas": [{"id": "X", "rotulo": "pessoa_suspeita", "posicao_m": 100}]}
    assert (await client.put("/api/pre-dado/mundo", json=ruim)).status_code == 422
    assert (await client.post("/api/pre-dado/reiniciar")).json() == {"ok": True}
    vazio = {"extensao_m": 6000, "problemas": [], "semaforos": mundo_semaforos(mundo), "lombadas": []}
    assert (await client.put("/api/pre-dado/mundo", json=vazio)).status_code == 200
    limpo = (await client.post("/api/pre-dado/dias", json={"data": "2026-11-28", "seed": 1, "enderecos": False})).json()
    assert limpo["placar"]["problemas_no_gabarito"] == 0
    assert len(limpo["resumo"]["ocorrencias"]) <= 1


def mundo_semaforos(mundo: dict) -> list[dict]:
    return [{"posicao_m": s["posicao_m"], "apagado": False} for s in mundo["semaforos"]]


def test_postgres_store_devolve_datahora_sem_fuso():
    """Regression: timestamptz comes back tz-aware; the pipeline compares naive datetimes (day 2 crashed)."""
    from datetime import datetime, timezone

    from app.pre_dado.db.postgres import _naive

    assert _naive(datetime(2026, 11, 28, 6, 3, tzinfo=timezone.utc)) == datetime(2026, 11, 28, 6, 3)
    assert _naive(datetime(2026, 11, 28, 6, 3)) == datetime(2026, 11, 28, 6, 3)
    assert _naive("OC-0001") == "OC-0001"
