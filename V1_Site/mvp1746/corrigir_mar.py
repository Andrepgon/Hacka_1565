"""Tira do mar as ocorrências sintéticas: move cada ponto que cai na água (ou colado nela) para a terra do MESMO bairro.

Usa a máscara de terra do pacote global-land-mask (~1 km), então é uma garantia de "na terra", não de "na rua".
Roda depois de gerar_ocorrencias.py, de dentro de mvp1746/ (abre base1746.db pelo caminho relativo).
Regrava a tabela ocorrencias e o arquivo data/ocorrencias_SINTETICAS.csv.gz; a pasta data/ precisa
existir. O pacote global-land-mask não está em requirements.txt.

Uso: pip install global-land-mask && python corrigir_mar.py   (regrava a tabela ocorrencias e o CSV)"""
import csv, gzip, math, random, sqlite3
import numpy as np
from global_land_mask import globe

# Distância, em graus (~400 m), dos 8 vizinhos conferidos por firme().
D = 0.004
VIZ = [(D, 0), (-D, 0), (0, D), (0, -D), (D, D), (-D, -D), (D, -D), (-D, D)]


def firme(lat, lon):
    """Diz se o ponto está em terra firme: terra no ponto e em pelo menos 5 dos 8 vizinhos a ~400 m.

    A exigência dos vizinhos evita praia e costão.

    Args:
        lat: Latitude em graus.
        lon: Longitude em graus.
    """
    if not globe.is_land(lat, lon):
        return False
    return sum(bool(globe.is_land(lat + a, lon + b)) for a, b in VIZ) >= 5


def main():
    """Move para terra firme os pontos da tabela ocorrencias que não estão nela e regrava tabela e CSV.

    Para cada ponto fora de terra firme, sorteia um ponto firme do mesmo bairro (ou o próprio ponto,
    se o bairro não tiver nenhum) e soma ruído gaussiano, tentando 40 vezes em cada escala de 0,0015,
    0,003, 0,006, 0,012 e 0,025 grau. Se nenhuma tentativa der terra firme, imprime "sem terra para"
    e o ponto fica onde estava. A semente fixa (1746) torna o resultado repetível. No fim imprime o
    total, quantos pontos estavam fora de terra firme e quantos ainda caem no mar.
    """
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
