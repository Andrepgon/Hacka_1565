"""Lista fechada do que o ônibus pode perceber, ligada ao catálogo de subtipos do time.

`data/subtipos_catalogo.csv` é uma cópia de `dados_SINTETICOS/subtipos_catalogo_APROXIMADO.csv`
(taxonomia aproximada, inspirada no 1746; a pasta `dados_SINTETICOS/` não está neste repositório).
O pré-dado só grava linhas cujo subtipo está em `ROTULOS`; o resto nunca vira ocorrência.
São 16 rótulos visíveis da rua. Nada sobre pessoas ou placas de veículo (regra 4 do AGENTS.md).

O órgão de cada subtipo (`Subtipo.orgao`) vem da coluna `orgao` deste CSV e vai para
`Ocorrencia.orgao_sugerido`. Ele não é lido de `app.protocolos`: o órgão do chamado é decidido no
pós-dado por `protocolos_prefeitura.csv`, e os dois arquivos não coincidem em todos os subtipos.
"""

import csv
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
CATALOGO_CSV = DATA_DIR / "subtipos_catalogo.csv"

# Rótulo que o detector de visão pode responder -> id do subtipo no catálogo.
ROTULOS: dict[str, int] = {
    "buraco": 14,
    "obra_concessionaria_mal_fechada": 16,
    "tampao_bueiro": 17,
    "lixo_na_via": 2,
    "entulho": 1,
    "animal_morto": 9,
    "mato_alto": 10,
    "alagamento": 85,
    "arvore_caida": 31,
    "poste_danificado": 26,
    "fio_caido": 27,
    "luminaria_apagada": 24,
    "semaforo_apagado": 40,
    "faixa_pedestre_apagada": 42,
    "veiculo_abandonado": 39,
    "ponto_onibus_danificado": 47,
}
# Resposta do detector quando o quadro não mostra problema nenhum.
ROTULO_NADA = "nada"
# Nome curto de cada rótulo, para os textos em português que o agente escreve.
NOME_CURTO = {
    "buraco": "buraco", "obra_concessionaria_mal_fechada": "obra de concessionária mal fechada",
    "tampao_bueiro": "tampão de bueiro", "lixo_na_via": "lixo na via", "entulho": "entulho",
    "animal_morto": "animal morto", "mato_alto": "mato alto", "alagamento": "alagamento",
    "arvore_caida": "árvore caída", "poste_danificado": "poste danificado", "fio_caido": "fio caído",
    "luminaria_apagada": "luminária apagada", "semaforo_apagado": "semáforo apagado",
    "faixa_pedestre_apagada": "faixa de pedestre apagada", "veiculo_abandonado": "veículo abandonado",
    "ponto_onibus_danificado": "ponto de ônibus danificado",
}
ROTULO_POR_SUBTIPO = {v: k for k, v in ROTULOS.items()}

# Raio de agrupamento em metros: tudo do mesmo subtipo a até essa distância é o mesmo problema.
# Os 15 m seguem o contrato (`raio_m DEFAULT 15`). Problemas que cobrem uma área usam raio maior:
# alagamento (85) 80 m, árvore caída (31) 25 m e semáforo apagado (40) 30 m. A nota
# "00 - Nascimento do dado" (seção 5) cita 50 m para o alagamento; o valor em vigor é este.
RAIO_PADRAO_M = 15.0
RAIO_POR_SUBTIPO = {85: 80.0, 31: 25.0, 40: 30.0}

# De quais subtipos cada tipo de evento de sinal pode ser evidência.
# `semaforo_parada_longa` está previsto no contrato, mas nenhum detector produz esse evento.
COMPATIVEL: dict[str, set[int]] = {
    "impacto_vertical": {14, 16, 17},
    "desvio_lateral": {31, 1, 14},
    "lentidao_anomala": {85, 31, 1},
    "semaforo_sem_parada": {40},
    "semaforo_parada_longa": {40},
}
# Subtipo assumido quando nenhum grupo compatível da câmera está por perto para dizer o que o
# sinal é (None = não dá para saber). O impacto vertical vira buraco (14), embora COMPATIVEL
# também aceite 16 e 17; o agente de percepção descarta desvio lateral e lentidão nesse caso.
SUBTIPO_SO_SINAL: dict[str, int | None] = {
    "impacto_vertical": 14,
    "desvio_lateral": None,
    "lentidao_anomala": None,
    "semaforo_sem_parada": 40,
    "semaforo_parada_longa": 40,
}


@dataclass(frozen=True)
class Subtipo:
    """Uma linha de `subtipos_catalogo.csv` que o ônibus consegue perceber.

    Attributes:
        id: id do subtipo no catálogo (o valor de `ROTULOS`).
        categoria: categoria do catálogo, por exemplo "Limpeza Urbana".
        subtipo: nome do serviço no catálogo; vira `Ocorrencia.subtipo`.
        orgao: órgão da coluna `orgao` do CSV; vira `Ocorrencia.orgao_sugerido`.
    """

    id: int
    categoria: str
    subtipo: str
    orgao: str


@lru_cache
def catalogo() -> dict[int, Subtipo]:
    """Lê do CSV só os subtipos percebíveis e devolve um dicionário id -> `Subtipo`.

    O CSV é a fonte única dos nomes, categorias e órgãos sugeridos. O resultado fica em cache
    (o arquivo é lido uma vez por processo).

    Returns:
        Um `Subtipo` para cada id de `ROTULOS`, indexado pelo id.

    Raises:
        LookupError: algum id de `ROTULOS` não está no CSV.
    """
    out: dict[int, Subtipo] = {}
    with CATALOGO_CSV.open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            sid = int(row["id"])
            if sid in ROTULO_POR_SUBTIPO:
                out[sid] = Subtipo(sid, row["categoria"], row["subtipo"], row["orgao"])
    missing = set(ROTULO_POR_SUBTIPO) - set(out)
    if missing:
        raise LookupError(f"subtypes missing from {CATALOGO_CSV.name}: {sorted(missing)}")
    return out


def raio_m(id_subtipo: int) -> float:
    """Devolve o raio de agrupamento do subtipo em metros (15 m quando não tem raio próprio)."""
    return RAIO_POR_SUBTIPO.get(id_subtipo, RAIO_PADRAO_M)
