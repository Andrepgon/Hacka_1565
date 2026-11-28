"""Tira do mar as ocorrências sintéticas: move cada ponto que cai na água (ou colado nela) para a terra do MESMO bairro.
Usa a máscara de terra do pacote global-land-mask (~1 km), então é uma garantia de "na terra", não de "na rua".
Uso: pip install global-land-mask && python corrigir_mar.py   (regrava a tabela ocorrencias e o CSV)"""
import csv, gzip, math, random, sqlite3
import numpy as np
from global_land_mask import globe

D = 0.004
VIZ = [(D, 0), (-D, 0), (0, D), (0, -D), (D, D), (-D, -D), (D, -D), (-D, D)]


def firme(lat, lon):
    """Terra no ponto e com terra em volta (>=5 de 8 vizinhos a ~400 m): evita praia e costão."""
    if not globe.is_land(lat, lon):
        return False
    return sum(bool(globe.is_land(lat + a, lon + b)) for a, b in VIZ) >= 5


def main():
    con = sqlite3.connect("base1746.db")
    cols = [r[1] for r in con.execute("pragma table_info(ocorrencias)")]
    rows = con.execute("select * from ocorrencias").fetchall()
    iLat, iLon, iB = cols.index("lat"), cols.index("lon"), cols.index("bairro")
    arr = np.array([(r[iLat], r[iLon]) for r in rows])
    ok = np.array([firme(a, b) for a, b in arr])
    bons = {}
    for r, o in zip(rows, ok):
        if o:
            bons.setdefault(r[iB], []).append((r[iLat], r[iLon]))
    rng = random.Random(1746)
    movidos = 0
    out = []
    for r, o in zip(rows, ok):
        r = list(r)
        if not o:
            base = bons.get(r[iB]) or []
            for esc in (0.0015, 0.003, 0.006, 0.012, 0.025):
                achou = False
                for _ in range(40):
                    if base:
                        la, lo = rng.choice(base)
                    else:
                        la, lo = r[iLat], r[iLon]
                    la += rng.gauss(0, esc); lo += rng.gauss(0, esc)
                    if firme(la, lo):
                        r[iLat], r[iLon] = round(la, 6), round(lo, 6); achou = True; break
                if achou:
                    break
            else:
                print("sem terra para", r[iB])
            movidos += 1
        out.append(r)
    con.execute("delete from ocorrencias")
    con.executemany("insert into ocorrencias values(" + ",".join("?" * len(cols)) + ")", out)
    con.commit()
    with gzip.open("data/ocorrencias_SINTETICAS.csv.gz", "wt", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh); w.writerow(cols); w.writerows(out)
    novo = np.array([(r[iLat], r[iLon]) for r in out])
    print(len(rows), "ocorrências;", movidos, "movidas;", "no mar agora:", int((~globe.is_land(novo[:, 0], novo[:, 1])).sum()))


if __name__ == "__main__":
    main()
