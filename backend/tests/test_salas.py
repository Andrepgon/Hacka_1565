"""One private demo per visitor: what one browser does never shows up for another (app/salas.py)."""

import httpx

from app.salas import COOKIE, Sala, Salas

NAVEGADOR = {"User-Agent": "Mozilla/5.0 (teste)"}


def _visitante(client: httpx.AsyncClient) -> httpx.AsyncClient:
    """Another browser on the same app: its own cookie jar."""
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=client.app), base_url="http://test", headers=NAVEGADOR)


async def _total_ocorrencias(c: httpx.AsyncClient) -> int:
    return (await c.get("/api/pre-dado/ocorrencias")).json()["total"]


async def test_dois_visitantes_nao_se_enxergam(make_client):
    script, _ = make_client()  # no browser header, no cookie: the shared state
    async with _visitante(script) as ana, _visitante(script) as bia:
        r = await ana.post("/api/pos-dado/dia", json={"enderecos": False})
        assert r.status_code == 200, r.text
        assert await _total_ocorrencias(ana) > 0
        assert (await ana.get("/api/pos-dado/chamados")).json()["total"] > 0

        assert await _total_ocorrencias(bia) == 0, "o dia da Ana não pode aparecer para a Bia"
        assert (await bia.get("/api/pos-dado/chamados")).json()["total"] == 0
        assert (await bia.get("/api/pos-dado/decisoes")).json()["total"] == 0
        assert await _total_ocorrencias(script) == 0, "nem para quem usa o estado compartilhado"

        # Bia restarting her demo leaves Ana's untouched.
        assert (await bia.post("/api/pos-dado/reiniciar")).status_code == 200
        assert await _total_ocorrencias(ana) > 0


async def test_rotas_e_gabarito_sao_de_cada_visitante(make_client):
    script, _ = make_client()
    async with _visitante(script) as ana, _visitante(script) as bia:
        await ana.post("/api/pos-dado/dia", json={"enderecos": False})
        plano = await ana.post("/api/rotas/propor", json={})
        assert plano.status_code == 200, plano.text
        assert (await ana.get("/api/rotas")).json().get("plano", "tem plano") is not None
        assert (await bia.get("/api/rotas")).json() == {"plano": None}

        # A good repair removes the problem from Ana's simulated world only.
        antes = len((await bia.get("/api/pre-dado/mundo")).json()["gabarito"]["problemas"])
        chamado = (await ana.get("/api/pos-dado/chamados")).json()["chamados"][0]["id"]
        baixa = await ana.post(f"/api/pos-dado/chamados/{chamado}/baixa", json={"qualidade": "bom"})
        assert baixa.status_code == 200, baixa.text
        assert len((await bia.get("/api/pre-dado/mundo")).json()["gabarito"]["problemas"]) == antes


async def test_cookie_marca_o_navegador_e_a_sala_continua(make_client):
    script, _ = make_client()
    async with _visitante(script) as ana:
        primeira = await ana.get("/api/pos-dado/painel")
        assert COOKIE in primeira.cookies, "o primeiro pedido de um navegador recebe o cookie da sala"
        sala = ana.cookies[COOKIE]
        await ana.post("/api/pos-dado/dia", json={"enderecos": False})
        segunda = await ana.get("/api/pre-dado/ocorrencias")
        assert COOKIE not in segunda.cookies and ana.cookies[COOKIE] == sala
        assert segunda.json()["total"] > 0


async def test_sem_navegador_e_sem_cookie_o_estado_e_compartilhado(make_client):
    um, _ = make_client()
    outro = httpx.AsyncClient(transport=httpx.ASGITransport(app=um.app), base_url="http://test")
    async with outro:
        r = await um.post("/api/pos-dado/dia", json={"enderecos": False})
        assert COOKIE not in r.cookies, "curl e scripts não recebem sala"
        assert await _total_ocorrencias(outro) == await _total_ocorrencias(um) > 0


async def test_chave_desligada_volta_ao_estado_unico(make_client):
    script, _ = make_client(salas_por_visitante=False)
    async with _visitante(script) as ana, _visitante(script) as bia:
        r = await ana.post("/api/pos-dado/dia", json={"enderecos": False})
        assert r.status_code == 200 and COOKIE not in r.cookies
        assert await _total_ocorrencias(bia) == await _total_ocorrencias(ana) > 0


def test_salas_tem_teto_e_a_mais_antiga_sai_primeiro():
    salas = Salas(lambda: Sala(pre_dado=object(), pos_dado=object(), rotas=object()), max_salas=2)
    a = salas.obter("a")
    salas.obter("b")
    assert salas.obter("a") is a  # touching "a" makes "b" the oldest
    salas.obter("c")
    assert len(salas) == 2 and salas.obter("a") is a
