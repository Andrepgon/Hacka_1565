"""O mundo simulado: onde os problemas estão escondidos (o gabarito) e o banco de imagens.

Nada aqui é medição real. O arquivo do mundo (`data/sim/mundo_padrao.json`) é o gabarito:
o código de percepção nunca o lê, só o simulador e o placar (regra 3 do AGENTS.md).
O banco de imagens (`data/imagens/manifesto.json`) diz o rótulo e o crédito de cada arquivo;
no repositório só está o manifesto, sem os arquivos de imagem.
"""

import json
import random
from pathlib import Path

from pydantic import BaseModel, Field

from app.pre_dado.catalogo import DATA_DIR, ROTULOS

MUNDO_PADRAO = DATA_DIR / "sim" / "mundo_padrao.json"
ROTA_PADRAO = DATA_DIR / "sim" / "rota.json"
IMAGENS_DIR = DATA_DIR / "imagens"

# Como cada tipo de problema aparece nos sensores. Rótulos fora destes conjuntos só aparecem na câmera.
VERTICAL = {"buraco", "tampao_bueiro", "obra_concessionaria_mal_fechada"}  # pancada no eixo vertical
ZONA_LENTA = {"alagamento"}  # o ônibus passa devagar
OBSTACULO = {"arvore_caida", "entulho"}  # o ônibus reduz e desvia
DESVIAVEL = {"buraco"}  # o motorista vê e desvia; só às vezes a roda cai


class Problema(BaseModel):
    """Um problema escondido no mundo simulado (item do gabarito).

    Attributes:
        id: id do problema no gabarito.
        rotulo: rótulo de `catalogo.ROTULOS`.
        posicao_m: onde o problema começa, em metros ao longo do trajeto.
        extensao_m: comprimento do problema no trajeto, em metros (0 para um ponto, como um buraco).
        severidade: de 0 a 1; aumenta o pico que o problema causa nos sensores.
    """

    id: str
    rotulo: str
    posicao_m: float
    extensao_m: float = 0.0
    severidade: float = Field(default=0.6, ge=0, le=1)

    @property
    def id_subtipo(self) -> int:
        """Id do subtipo do rótulo no catálogo."""
        return ROTULOS[self.rotulo]


class Semaforo(BaseModel):
    """Um semáforo do mundo simulado.

    Attributes:
        posicao_m: posição em metros ao longo do trajeto.
        apagado: True quando o semáforo está apagado hoje (item do gabarito).
    """

    posicao_m: float
    apagado: bool = False


class Lombada(BaseModel):
    """Uma lombada do mundo simulado.

    Attributes:
        posicao_m: posição em metros ao longo do trajeto.
        conhecida: True quando a lombada já está na lista da cidade; só as conhecidas são
            filtradas do impacto vertical.
    """

    posicao_m: float
    conhecida: bool = True  # já está na lista de lombadas da cidade


class Mundo(BaseModel):
    """O mundo simulado de um trecho: problemas, semáforos e lombadas, por posição no trajeto.

    Attributes:
        descricao: texto livre que descreve o cenário.
        extensao_m: metros do trajeto simulados; a viagem para no menor entre isto e o comprimento da rota.
        problemas: problemas escondidos (gabarito).
        semaforos: semáforos do trecho, na ordem da lista (o índice identifica o semáforo).
        lombadas: lombadas do trecho, conhecidas ou não.
    """

    descricao: str = ""
    extensao_m: float = 6000.0
    problemas: list[Problema] = Field(default_factory=list)
    semaforos: list[Semaforo] = Field(default_factory=list)
    lombadas: list[Lombada] = Field(default_factory=list)

    def sem_problemas(self) -> "Mundo":
        """Devolve uma cópia das mesmas ruas num dia comum: sem problemas e com todos os semáforos funcionando."""
        return self.model_copy(
            update={"problemas": [], "semaforos": [s.model_copy(update={"apagado": False}) for s in self.semaforos]}
        )


def carregar_mundo(path: Path = MUNDO_PADRAO) -> Mundo:
    """Lê o arquivo do mundo simulado e devolve o `Mundo` validado.

    Args:
        path: arquivo JSON do mundo; por padrão `data/sim/mundo_padrao.json`.

    Returns:
        O `Mundo` lido do arquivo.

    Raises:
        ValueError: algum problema tem rótulo fora da lista fechada de `catalogo.ROTULOS`
            (ou o JSON não passa na validação do Pydantic, cujo erro também é um ValueError).
    """
    mundo = Mundo.model_validate(json.loads(path.read_text(encoding="utf-8")))
    unknown = {p.rotulo for p in mundo.problemas} - set(ROTULOS)
    if unknown:
        raise ValueError(f"labels outside the closed list: {sorted(unknown)}")
    return mundo


class BancoImagens:
    """Arquivos de imagem por rótulo. O simulador escolhe qual imagem a câmera "tira".

    A API lê o atributo `_info` para saber quais arquivos o banco conhece.

    Attributes:
        pasta: pasta onde ficam os arquivos de imagem.
    """

    def __init__(self, entradas: list[dict], pasta: Path = IMAGENS_DIR):
        """Indexa as entradas do manifesto por rótulo e por nome de arquivo.

        Args:
            entradas: itens do manifesto, cada um com "arquivo", "rotulo" e, opcional, "credito".
            pasta: pasta onde ficam os arquivos de imagem.
        """
        self.pasta = pasta
        self._por_rotulo: dict[str, list[str]] = {}
        self._info: dict[str, dict] = {}
        for e in entradas:
            self._por_rotulo.setdefault(e["rotulo"], []).append(e["arquivo"])
            self._info[e["arquivo"]] = e

    def escolher(self, rotulo: str, rng: random.Random) -> str:
        """Sorteia um arquivo do rótulo e devolve o nome dele.

        Sem arquivo para o rótulo, sorteia entre os de "nada"; sem nenhum, devolve
        "sem_imagem.jpg", um nome que não está no manifesto.

        Args:
            rotulo: o que a câmera vê naquele ponto.
            rng: gerador aleatório da viagem, para o sorteio ser reproduzível.

        Returns:
            O nome do arquivo escolhido.
        """
        arquivos = self._por_rotulo.get(rotulo) or self._por_rotulo.get("nada") or ["sem_imagem.jpg"]
        return rng.choice(arquivos)

    def rotulo_de(self, arquivo: str) -> str:
        """Devolve o rótulo que o manifesto declara para o arquivo ("nada" se o arquivo não está no manifesto)."""
        return self._info.get(arquivo, {}).get("rotulo", "nada")

    def credito_de(self, arquivo: str) -> str | None:
        """Devolve o crédito da imagem no manifesto, ou None quando não há."""
        return self._info.get(arquivo, {}).get("credito")

    def caminho(self, arquivo: str) -> Path:
        """Devolve o caminho do arquivo dentro da pasta do banco, usando só o nome do arquivo."""
        return self.pasta / Path(arquivo).name  # só o nome: nunca sai da pasta do banco

    def existe(self, arquivo: str) -> bool:
        """Diz se o arquivo de imagem existe no disco, na pasta do banco."""
        return self.caminho(arquivo).is_file()


def carregar_banco(pasta: Path = IMAGENS_DIR) -> BancoImagens:
    """Lê `manifesto.json` da pasta e devolve o banco de imagens.

    Args:
        pasta: pasta do banco; por padrão `data/imagens`.

    Returns:
        O `BancoImagens` com as entradas do manifesto, ou vazio se o manifesto não existe.
    """
    manifesto = pasta / "manifesto.json"
    entradas = json.loads(manifesto.read_text(encoding="utf-8"))["imagens"] if manifesto.exists() else []
    return BancoImagens(entradas, pasta)
