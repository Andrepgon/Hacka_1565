"""Extrai o trajeto de uma linha de ônibus do GTFS da SMTR e grava em backend/data/sim/rota.json.

GTFS (General Transit Feed Specification) é o formato aberto de horários e trajetos do transporte
público. SMTR é a Secretaria Municipal de Transportes do Rio. Rode na pasta backend/:

    python scripts/extrair_rota.py <gtfs_schedule.zip> 867

Fonte: GTFS da SMTR, Prefeitura do Rio de Janeiro (dados.mobilidade.rio/gtfs/schedule). O zip usado
no projeto vem do repositório do desafio (mobilidade/referencias/gtfs_schedule.zip). O recorte fica
versionado em backend/data/ para o deploy não depender de serviço de fora na hora da demo.

O script escolhe o shape (traçado) com mais viagens da linha em trips.txt, que é um sentido só, e
grava todos os pontos dele na ordem de shape_pt_sequence, como lista de [lat, lon]. Não corta o
trajeto nem registra a data do zip. O simulador lê o arquivo como a rua dos ônibus
(app.pre_dado.sim.mundo.ROTA_PADRAO). A linha 867 (Barra de Guaratiba - Terminal Campo Grande) foi
escolhida porque o piloto realista é na Zona Oeste, onde já rodam os ônibus novos com câmera frontal.
Só usa a biblioteca padrão.
"""

import csv
import io
import json
import sys
import zipfile
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "data" / "sim" / "rota.json"


def rows(zf: zipfile.ZipFile, name: str):
    """Lê um CSV de dentro do zip do GTFS e devolve as linhas uma a uma.

    Args:
        zf: zip do GTFS já aberto.
        name: nome do arquivo dentro do zip, por exemplo "routes.txt".

    Yields:
        Um dicionário por linha do CSV (nome da coluna -> valor em texto). O arquivo é fechado
        quando a iteração termina.
    """
    with zf.open(name) as fh:
        yield from csv.DictReader(io.TextIOWrapper(fh, encoding="utf-8-sig"))


def main(gtfs_zip: str, short_name: str) -> None:
    """Grava em OUT o trajeto mais usado da linha e imprime um resumo.

    Usa a primeira rota de routes.txt cujo route_short_name é igual a `short_name`. Conta quantas
    viagens de trips.txt usam cada shape_id dessa rota e fica com o mais frequente. O JSON gravado
    tem as chaves linha, nome, shape_id, fonte e pontos ([lat, lon] na ordem do trajeto).

    Args:
        gtfs_zip: caminho do gtfs_schedule.zip.
        short_name: número da linha como aparece no GTFS (route_short_name), por exemplo "867".

    Raises:
        StopIteration: nenhuma rota tem esse route_short_name.
        ValueError: nenhuma viagem da rota tem shape_id.
    """
    with zipfile.ZipFile(gtfs_zip) as zf:
        route = next(r for r in rows(zf, "routes.txt") if r["route_short_name"] == short_name)
        shape_ids: dict[str, int] = {}
        for trip in rows(zf, "trips.txt"):
            if trip["route_id"] == route["route_id"] and trip.get("shape_id"):
                shape_ids[trip["shape_id"]] = shape_ids.get(trip["shape_id"], 0) + 1
        shape_id = max(shape_ids, key=shape_ids.get)  # o traçado mais usado da linha
        points = [
            (int(r["shape_pt_sequence"]), float(r["shape_pt_lat"]), float(r["shape_pt_lon"]))
            for r in rows(zf, "shapes.txt")
            if r["shape_id"] == shape_id
        ]
    points.sort()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(
        json.dumps(
            {
                "linha": short_name,
                "nome": route.get("route_long_name", ""),
                "shape_id": shape_id,
                "fonte": "GTFS SMTR, Prefeitura do Rio de Janeiro",
                "pontos": [[lat, lon] for _, lat, lon in points],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    print(f"linha {short_name}: shape {shape_id}, {len(points)} pontos -> {OUT}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
