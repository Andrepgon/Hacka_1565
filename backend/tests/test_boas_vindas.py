"""Testa a tela /boas-vindas sem rede: um arquivo só, ilustração em laço que nunca diz que é "ao vivo"."""

from pathlib import Path

PAGINA = Path(__file__).parent.parent / "app" / "static" / "boas-vindas.html"


async def test_boas_vindas_e_servida(make_client):
    """Garante que /boas-vindas responde HTML, cita o GTFS (dados de horário do transporte) da SMTR como dado real, marca o chamado como Simulado e nunca diz "ao vivo"."""
    client, _ = make_client()
    r = await client.get("/boas-vindas")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    # O que é real na história aparece com o nome da fonte.
    assert "GTFS da SMTR" in r.text
    # O chamado do 1746 na história continua marcado como simulado.
    assert "Simulado" in r.text
    assert "ao vivo" not in r.text.lower()


def test_boas_vindas_e_um_arquivo_so():
    """Garante que a página não carrega script, fonte nem biblioteca de fora, não tem sobra de template e tem as seis batidas em laço, sem tela final."""
    html = PAGINA.read_text(encoding="utf-8")
    # Sem biblioteca, sem fonte externa, sem build.
    assert "<script src" not in html and "<link" not in html
    # Nada sobrou do canvas de design.
    assert "{{" not in html
    for valor in ('"normal"', '"em_construcao"', '"fora"'):
        # Os três estados da batida das rotas.
        assert valor in html
    for n in range(1, 7):
        # As seis batidas.
        assert f'class="batida b{n}"' in html
    # Fica em laço: sem tela de encerramento e sem botão de saída.
    assert 'class="batida b7"' not in html and "data-cta" not in html
