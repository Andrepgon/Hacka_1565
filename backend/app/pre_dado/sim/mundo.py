"""The simulated world: where the problems are hidden (ground truth) and the image bank.

Nothing here is real measurement. The world file (`data/sim/mundo_padrao.json`) is the
answer key: the perception code never reads it, only the simulator and the scoreboard do.
"""

import json
import random
from pathlib import Path

from pydantic import BaseModel, Field

from app.pre_dado.catalogo import DATA_DIR, ROTULOS

MUNDO_PADRAO = DATA_DIR / "sim" / "mundo_padrao.json"
ROTA_PADRAO = DATA_DIR / "sim" / "rota.json"
IMAGENS_DIR = DATA_DIR / "imagens"

# How each kind of problem shows up in the sensors.
VERTICAL = {"buraco", "tampao_bueiro", "obra_concessionaria_mal_fechada"}  # bump on the vertical axis
ZONA_LENTA = {"alagamento"}  # the bus crawls through it
OBSTACULO = {"arvore_caida", "entulho"}  # the bus slows down and swerves
DESVIAVEL = {"buraco"}  # the driver sees it and swerves around it; only some wheels go in


class Problema(BaseModel):
    id: str
    rotulo: str
    posicao_m: float
    extensao_m: float = 0.0
    severidade: float = Field(default=0.6, ge=0, le=1)

    @property
    def id_subtipo(self) -> int:
        return ROTULOS[self.rotulo]


class Semaforo(BaseModel):
    posicao_m: float
    apagado: bool = False


class Lombada(BaseModel):
    posicao_m: float
    conhecida: bool = True  # already in the city's list of speed bumps


class Mundo(BaseModel):
    descricao: str = ""
    extensao_m: float = 6000.0
    problemas: list[Problema] = Field(default_factory=list)
    semaforos: list[Semaforo] = Field(default_factory=list)
    lombadas: list[Lombada] = Field(default_factory=list)

    def sem_problemas(self) -> "Mundo":
        """Same streets on an ordinary day: no problems, every traffic light working."""
        return self.model_copy(
            update={"problemas": [], "semaforos": [s.model_copy(update={"apagado": False}) for s in self.semaforos]}
        )


def carregar_mundo(path: Path = MUNDO_PADRAO) -> Mundo:
    mundo = Mundo.model_validate(json.loads(path.read_text(encoding="utf-8")))
    unknown = {p.rotulo for p in mundo.problemas} - set(ROTULOS)
    if unknown:
        raise ValueError(f"labels outside the closed list: {sorted(unknown)}")
    return mundo


class BancoImagens:
    """Image files by label. The simulator picks which image the camera 'takes'."""

    def __init__(self, entradas: list[dict], pasta: Path = IMAGENS_DIR):
        self.pasta = pasta
        self._por_rotulo: dict[str, list[str]] = {}
        self._info: dict[str, dict] = {}
        for e in entradas:
            self._por_rotulo.setdefault(e["rotulo"], []).append(e["arquivo"])
            self._info[e["arquivo"]] = e

    def escolher(self, rotulo: str, rng: random.Random) -> str:
        arquivos = self._por_rotulo.get(rotulo) or self._por_rotulo.get("nada") or ["sem_imagem.jpg"]
        return rng.choice(arquivos)

    def rotulo_de(self, arquivo: str) -> str:
        return self._info.get(arquivo, {}).get("rotulo", "nada")

    def credito_de(self, arquivo: str) -> str | None:
        return self._info.get(arquivo, {}).get("credito")

    def caminho(self, arquivo: str) -> Path:
        return self.pasta / Path(arquivo).name  # name only: never leaves the bank folder

    def existe(self, arquivo: str) -> bool:
        return self.caminho(arquivo).is_file()


def carregar_banco(pasta: Path = IMAGENS_DIR) -> BancoImagens:
    manifesto = pasta / "manifesto.json"
    entradas = json.loads(manifesto.read_text(encoding="utf-8"))["imagens"] if manifesto.exists() else []
    return BancoImagens(entradas, pasta)
