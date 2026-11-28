"""Um dia simulado de ponta a ponta: mundo -> viagens -> agente de percepção -> linhas -> placar.

O gabarito do mundo simulado só é lido aqui no placar e no simulador; o agente de percepção
nunca o vê (regra 3 do AGENTS.md).
"""

from datetime import date, datetime, timedelta

from pydantic import BaseModel, Field

from app.pre_dado.agente.percepcao import AgentePercepcao, Geocodificador, Politica, ResumoDia
from app.pre_dado.catalogo import raio_m
from app.pre_dado.db.store import PreDadoStore
from app.pre_dado.geo import Rota, haversine_m
from app.pre_dado.models import Ocorrencia
from app.pre_dado.sinal.detector import Limiares, NormalDoTrecho, aprender_normal
from app.pre_dado.sim.mundo import BancoImagens, Mundo
from app.pre_dado.sim.viagem import simular_dia
from app.pre_dado.visao.detector import DetectorVisao

VIAGENS_HISTORICO = 20  # viagens comuns usadas para aprender o normal de cada trecho
FOLGA_PLACAR_M = 45.0  # a câmera vê o problema antes de chegar nele


class Placar(BaseModel):
    """Resultado da percepção comparado com o gabarito do mundo simulado.

    Attributes:
        problemas_no_gabarito: problemas escondidos no mundo mais os semáforos apagados.
        encontrados: itens do gabarito com ao menos uma ocorrência que bate; cada um traz "id",
            "rotulo", "posicao_m" e "ocorrencias" (ids das ocorrências que bateram).
        perdidos: itens do gabarito sem ocorrência que bata, com "id", "rotulo" e "posicao_m".
        alarmes_falsos: ocorrências que não bateram com nenhum item, com "id", "subtipo" e "motivo".
    """

    problemas_no_gabarito: int
    encontrados: list[dict] = Field(default_factory=list)
    perdidos: list[dict] = Field(default_factory=list)
    alarmes_falsos: list[dict] = Field(default_factory=list)


def normal_do_mundo(mundo: Mundo, rota: Rota, banco: BancoImagens, lim: Limiares = Limiares()) -> NormalDoTrecho:
    """Aprende o normal do trecho com um histórico simulado das mesmas ruas num dia comum.

    Simula `VIAGENS_HISTORICO` viagens no mundo sem problemas e com todos os semáforos
    funcionando, num dia e com uma seed fixos (1/11/2026, seed 9000), e aprende delas o normal.
    Com os mesmos argumentos, o resultado é sempre o mesmo.

    Args:
        mundo: mundo simulado; os problemas são retirados antes de simular.
        rota: trajeto da linha.
        banco: banco de imagens usado pelo simulador para os quadros.
        lim: limiares do detector de sinal.

    Returns:
        O `NormalDoTrecho` por célula do trajeto e por semáforo do mundo.
    """
    historico = simular_dia(mundo.sem_problemas(), rota, banco, dia=datetime(2026, 11, 1),
                            viagens=VIAGENS_HISTORICO, seed=9_000)
    return aprender_normal(historico, [s.posicao_m for s in mundo.semaforos], lim)


def placar(mundo: Mundo, rota: Rota, ocorrencias: list[Ocorrencia]) -> Placar:
    """Compara as ocorrências com o gabarito e devolve o `Placar`.

    O gabarito são os problemas do mundo (no meio da sua extensão) e os semáforos apagados.
    Uma ocorrência bate com um item quando tem o mesmo subtipo e está a até
    `raio_m(subtipo) + extensão/2 + FOLGA_PLACAR_M` metros dele. Uma ocorrência pode bater com
    mais de um item. O status da ocorrência não entra na comparação.

    Args:
        mundo: mundo simulado com o gabarito.
        rota: trajeto usado para converter a posição do gabarito em lat/lon.
        ocorrencias: ocorrências a avaliar.

    Returns:
        O `Placar` com encontrados, perdidos e alarmes falsos.
    """
    gabarito = [(p.id, p.rotulo, p.id_subtipo, p.posicao_m + p.extensao_m / 2, p.extensao_m) for p in mundo.problemas]
    gabarito += [(f"SEM-{i}", "semaforo_apagado", 40, s.posicao_m, 0.0)
                 for i, s in enumerate(mundo.semaforos) if s.apagado]
    out = Placar(problemas_no_gabarito=len(gabarito))
    usadas: set[str] = set()
    for gid, rotulo, id_subtipo, pos, extensao in gabarito:
        lat, lon = rota.ponto(pos)
        achou = [o for o in ocorrencias if o.subtipo_id == id_subtipo
                 and haversine_m(o.lat, o.lon, lat, lon) <= raio_m(id_subtipo) + extensao / 2 + FOLGA_PLACAR_M]
        item = {"id": gid, "rotulo": rotulo, "posicao_m": pos}
        if achou:
            usadas |= {o.id for o in achou}
            out.encontrados.append({**item, "ocorrencias": [o.id for o in achou]})
        else:
            out.perdidos.append(item)
    out.alarmes_falsos = [{"id": o.id, "subtipo": o.subtipo, "motivo": o.motivo}
                          for o in ocorrencias if o.id not in usadas]
    return out


async def rodar_dia(
    *,
    mundo: Mundo,
    rota: Rota,
    banco: BancoImagens,
    detector: DetectorVisao,
    store: PreDadoStore,
    dia: date,
    viagens: int = 12,
    seed: int = 1,
    politica: Politica = Politica(),
    limiares: Limiares = Limiares(),
    geocodificar: Geocodificador | None = None,
    normal: NormalDoTrecho | None = None,
) -> tuple[ResumoDia, Placar]:
    """Simula a frota de um dia, roda o agente de percepção e devolve o resumo do dia e o placar.

    As ocorrências são gravadas no `store` pelo agente. Rodar dias seguidos sobre o mesmo store
    faz as ocorrências persistirem de um dia para o outro.

    Args:
        mundo: mundo simulado do dia.
        rota: trajeto da linha.
        banco: banco de imagens dos quadros.
        detector: detector de visão que o agente usa.
        store: onde o agente lê e grava ocorrências, capturas e eventos.
        dia: dia simulado; as viagens começam às 6h dele.
        viagens: quantas viagens simular no dia.
        seed: seed do dia; a mesma seed repete as mesmas viagens.
        politica: política do agente de percepção (tetos e mínimos).
        limiares: limiares do detector de sinal.
        geocodificar: função que dá rua e bairro para um lat/lon; None deixa sem endereço.
        normal: normal do trecho já aprendido; None aprende de novo com `normal_do_mundo`.

    Returns:
        A tupla (resumo do dia do agente, placar contra o gabarito).
    """
    normal = normal or normal_do_mundo(mundo, rota, banco, limiares)
    dia_dt = datetime.combine(dia, datetime.min.time())
    frota = simular_dia(mundo, rota, banco, dia=dia_dt, viagens=viagens, seed=seed)
    agente = AgentePercepcao(detector=detector, store=store, banco=banco, politica=politica,
                             limiares=limiares, geocodificar=geocodificar)
    resumo = await agente.processar_dia(
        frota, dia=dia, normal=normal,
        lombadas_conhecidas_m=[lomb.posicao_m for lomb in mundo.lombadas if lomb.conhecida],
        semaforos_m=[s.posicao_m for s in mundo.semaforos],
    )
    return resumo, placar(mundo, rota, resumo.ocorrencias)


# `timedelta` está em __all__, mas este módulo não o usa.
__all__ = ["Placar", "normal_do_mundo", "placar", "rodar_dia", "timedelta"]
