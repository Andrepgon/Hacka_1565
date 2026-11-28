"""Closed list of what the bus can perceive, tied to the team's subtype catalogue.

`data/subtipos_catalogo.csv` is a copy of `dados_SINTETICOS/subtipos_catalogo_APROXIMADO.csv`
(approximate taxonomy inspired by the 1746). The pre-dado only writes rows whose subtype is in
`ROTULOS` below; anything else never becomes an occurrence. People and licence plates are out.
"""

import csv
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
CATALOGO_CSV = DATA_DIR / "subtipos_catalogo.csv"

# Label the vision detector may answer -> subtype id in the catalogue.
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
ROTULO_NADA = "nada"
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

# Grouping radius in meters. Problems that cover an area use a wider one.
RAIO_PADRAO_M = 15.0
RAIO_POR_SUBTIPO = {85: 80.0, 31: 25.0, 40: 30.0}

# Which subtypes each kind of signal event can be evidence of.
COMPATIVEL: dict[str, set[int]] = {
    "impacto_vertical": {14, 16, 17},
    "desvio_lateral": {31, 1, 14},
    "lentidao_anomala": {85, 31, 1},
    "semaforo_sem_parada": {40},
    "semaforo_parada_longa": {40},
}
# Subtype assumed when a signal has no image to say what it is (None = not enough to tell).
SUBTIPO_SO_SINAL: dict[str, int | None] = {
    "impacto_vertical": 14,
    "desvio_lateral": None,
    "lentidao_anomala": None,
    "semaforo_sem_parada": 40,
    "semaforo_parada_longa": 40,
}


@dataclass(frozen=True)
class Subtipo:
    id: int
    categoria: str
    subtipo: str
    orgao: str


@lru_cache
def catalogo() -> dict[int, Subtipo]:
    """Perceivable subtypes only, read from the CSV (single source for names and bodies)."""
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
    return RAIO_POR_SUBTIPO.get(id_subtipo, RAIO_PADRAO_M)
