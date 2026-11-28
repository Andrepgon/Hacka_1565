"""Extract one bus line's path from the SMTR GTFS into backend/data/sim/rota.json.

    python scripts/extrair_rota.py <gtfs_schedule.zip> 867

Source: GTFS of SMTR, Prefeitura do Rio de Janeiro (dados.mobilidade.rio/gtfs/schedule).
The output is a list of [lat, lon] points in travel order. Only the standard library is used.
"""

import csv
import io
import json
import sys
import zipfile
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "data" / "sim" / "rota.json"


def rows(zf: zipfile.ZipFile, name: str):
    with zf.open(name) as fh:
        yield from csv.DictReader(io.TextIOWrapper(fh, encoding="utf-8-sig"))


def main(gtfs_zip: str, short_name: str) -> None:
    with zipfile.ZipFile(gtfs_zip) as zf:
        route = next(r for r in rows(zf, "routes.txt") if r["route_short_name"] == short_name)
        shape_ids: dict[str, int] = {}
        for trip in rows(zf, "trips.txt"):
            if trip["route_id"] == route["route_id"] and trip.get("shape_id"):
                shape_ids[trip["shape_id"]] = shape_ids.get(trip["shape_id"], 0) + 1
        shape_id = max(shape_ids, key=shape_ids.get)  # the most used path of the line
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
