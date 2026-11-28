"""Testa os protocolos da Prefeitura: a tabela cobre todo rótulo que o sistema detecta, tem fonte e calcula o prazo certo."""

from datetime import datetime

import pytest

from app.pre_dado.catalogo import ROTULOS
from app.protocolos import ProtocoloDesconhecido, carregar, prazo_final, protocolo, via_especial

# Sexta-feira, 27/11/2026, 10h.
SEXTA_10H = datetime(2026, 11, 27, 10, 0)


def test_todo_rotulo_detectavel_tem_protocolo_com_fonte():
    """Garante que cada rótulo da lista fechada tem um protocolo com o mesmo subtipo, órgão, serviço oficial, fonte em pref.rio ou 1746.rio e data de consulta 2026-11-28."""
    tabela = carregar()
    assert set(tabela) == set(ROTULOS), "cada rótulo da lista fechada precisa de um protocolo"
    for rotulo, p in tabela.items():
        assert p.subtipo_id == ROTULOS[rotulo]
        assert p.fonte_url.startswith(("https://pref.rio/servicos/", "https://www.1746.rio/"))
        assert p.orgao and p.servico_oficial and p.consultado_em == "2026-11-28"


def test_valores_oficiais_que_o_produto_usa():
    """Garante os órgãos e prazos oficiais usados no produto (buraco na SECONSERVA em 6 dias úteis, semáforo em 24 horas, árvore caída no COR sem prazo, veículo abandonado na SEOP) e a busca pelo id do subtipo."""
    assert (protocolo("buraco").orgao, protocolo("buraco").prazo_texto) == ("SECONSERVA", "6 dias úteis")
    assert protocolo("semaforo_apagado").prazo_texto == "24 horas"
    assert protocolo("tampao_bueiro").orgao == "SECONSERVA"
    assert protocolo("alagamento").orgao == "SECONSERVA"
    assert protocolo("arvore_caida").orgao == "COR" and protocolo("arvore_caida").prazo_unidade == "sem_prazo"
    assert protocolo("veiculo_abandonado").orgao == "SEOP"
    # Pelo id do subtipo no catálogo.
    assert protocolo(14) is protocolo("buraco")


def test_prazo_final_por_unidade():
    """Garante o prazo final a partir de sexta 10h em cada unidade: dias úteis (pula o fim de semana), horas, dias corridos e sem prazo (None)."""
    # 6 dias úteis.
    assert prazo_final(protocolo("buraco"), SEXTA_10H) == datetime(2026, 12, 7, 10, 0)
    # 24 horas.
    assert prazo_final(protocolo("semaforo_apagado"), SEXTA_10H) == datetime(2026, 11, 28, 10, 0)
    # 20 dias corridos.
    assert prazo_final(protocolo("mato_alto"), SEXTA_10H) == datetime(2026, 12, 17, 10, 0)
    assert prazo_final(protocolo("arvore_caida"), SEXTA_10H) is None


def test_sem_protocolo_nao_chuta_orgao():
    """Garante que um rótulo sem protocolo levanta ProtocoloDesconhecido em vez de inventar um órgão."""
    with pytest.raises(ProtocoloDesconhecido):
        protocolo("disco_voador")


def test_vias_concedidas():
    """Garante que vias concedidas são reconhecidas pela concessionária (LAMSA, RIOSP) e que uma via comum devolve None."""
    assert via_especial("Avenida Governador Carlos Lacerda")[0].startswith("LAMSA")
    assert via_especial("Rodovia Presidente Dutra")[0].startswith("RIOSP")
    assert via_especial("Estrada do Monteiro") is None
