"""Coloca cada chamado SINTÉTICO sobre uma RUA REAL do OpenStreetMap (coordenada na própria via + nome real da rua).

Precisa de internet (Overpass API) — rode no seu computador:   python3 ruas_reais.py
  1) baixa as ruas nomeadas do município em ladrilhos (cache em ruas_cache/)
  2) associa cada rua ao bairro mais próximo (centroide aproximado) e sorteia, para cada chamado, uma rua
     do bairro (probabilidade ~ extensão da via) e um ponto AO LONGO da via
  3) atualiza base1746.db (lat, lon, logradouro, precisao='osm_rua') e exporta data/chamados_..._ruas_osm.csv.gz
Os chamados continuam SINTÉTICOS; só a localização passa a cair em ruas existentes.
Limites: bairro↔rua é por proximidade ao centroide (ruas na divisa podem ir para o bairro vizinho);
número do imóvel não existe (logradouro = só o nome da rua).
Teste offline: python3 ruas_reais.py --fixture tests/fixture_overpass.json

Nenhum script da cadeia que gera o site chama este módulo; só o teste
test_ruas_reais_ponto_cai_sobre_a_via o importa.
"""
import argparse, csv, gzip, json, math, os, random, sqlite3, sys, time, urllib.parse, urllib.request
from bairros import BAIRROS, bairro_mais_proximo

OVERPASS = "https://overpass-api.de/api/interpreter"
# Classes de via do OSM (tag highway) que são baixadas, com o peso que multiplica a extensão no sorteio.
PESO_CLASSE = {"trunk": 3, "primary": 3, "secondary": 3, "tertiary": 3, "residential": 4, "unclassified": 2, "living_street": 1}
# Caixa do município (os mesmos limites de bairros.BBOX) e tamanho de cada ladrilho, em graus.
LAT0, LAT1, LON0, LON1, PASSO_LAT, PASSO_LON = -23.09, -22.74, -43.80, -43.09, 0.05, 0.10


def _get_tile(s, w, n, e, cache):
    """Devolve o JSON da Overpass com as vias nomeadas de um ladrilho, usando o cache em disco.

    O arquivo de cache é <cache>/<s>_<w>.json. Sem cache, tenta a Overpass 4 vezes, esperando
    10, 20, 30 e 40 s depois de cada falha.

    Args:
        s: Latitude sul do ladrilho, em graus.
        w: Longitude oeste.
        n: Latitude norte.
        e: Longitude leste.
        cache: Pasta do cache.

    Raises:
        SystemExit: As 4 tentativas falharam.
    """
    f = os.path.join(cache, f"{s:.2f}_{w:.2f}.json")
    if os.path.exists(f):
        return json.load(open(f))
    q = (f'[out:json][timeout:180];way["highway"~"^({"|".join(PESO_CLASSE)})$"]["name"]({s},{w},{n},{e});out geom;')
    for tent in range(4):
        try:
            req = urllib.request.Request(OVERPASS, data=urllib.parse.urlencode({"data": q}).encode(),
                                         headers={"User-Agent": "hackathon-1746-demo/1.0"})
            d = json.load(urllib.request.urlopen(req, timeout=240))
            os.makedirs(cache, exist_ok=True); json.dump(d, open(f, "w"))
            return d
        except Exception as ex:
            print(f"  tentativa {tent+1} falhou ({ex}); aguardando…", file=sys.stderr); time.sleep(10 * (tent + 1))
    raise SystemExit("Overpass indisponível. Tente de novo mais tarde.")


def carregar_vias(fixture=None, cache="ruas_cache"):
    """Carrega as vias nomeadas e devolve {id da via no OSM: (nome, classe highway, [(lat, lon), ...])}.

    Com fixture, lê só esse arquivo JSON, sem rede. Sem fixture, percorre a caixa do município em
    ladrilhos (_get_tile). Ficam só as vias com pelo menos 2 pontos.

    Args:
        fixture: Caminho de um JSON no formato da Overpass, ou None para baixar.
        cache: Pasta do cache dos ladrilhos.
    """
    docs = [json.load(open(fixture))] if fixture else []
    if not fixture:
        lat = LAT0
        while lat < LAT1:
            lon = LON0
            while lon < LON1:
                print(f"baixando ladrilho {lat:.2f},{lon:.2f}…")
                docs.append(_get_tile(lat, lon, lat + PASSO_LAT, lon + PASSO_LON, cache)); lon += PASSO_LON
            lat += PASSO_LAT
    vias = {}
    for d in docs:
        for el in d.get("elements", []):
            g = el.get("geometry")
            if el.get("type") == "way" and g and len(g) >= 2 and el["id"] not in vias:
                vias[el["id"]] = (el["tags"].get("name"), el["tags"].get("highway"), [(p["lat"], p["lon"]) for p in g])
    return vias


def _m(a, b):
    """Devolve a distância aproximada em metros entre dois pontos (lat, lon)."""
    return math.hypot((b[1] - a[1]) * math.cos(math.radians(a[0])) * 111320, (b[0] - a[0]) * 110570)


def indexar(vias):
    """Agrupa as vias por bairro e devolve {bairro: [(nome, pontos, comprimentos acumulados em m, peso), ...]}.

    O bairro é o do centroide mais próximo do vértice do meio da via. Descarta via com menos de 15 m e
    via cujo vértice do meio fica a mais de max(1,5 km, 3 × a dispersão do bairro) do centroide.
    O peso é a extensão vezes PESO_CLASSE da classe (1 para classe fora da tabela).

    Args:
        vias: Saída de carregar_vias().
    """
    por = {}
    for nome, hw, pts in vias.values():
        acum = [0.0]
        for a, b in zip(pts, pts[1:]):
            acum.append(acum[-1] + _m(a, b))
        if acum[-1] < 15:
            continue
        mid = pts[len(pts) // 2]
        b, km = bairro_mais_proximo(*mid)
        if km > max(1.5, b[6] * 111 * 3):
            continue
        por.setdefault(b[0], []).append((nome, pts, acum, acum[-1] * PESO_CLASSE.get(hw, 1)))
    return por


def ponto_na_via(via, rng):
    """Sorteia um ponto uniforme ao longo da via e devolve (nome, lat, lon).

    Args:
        via: Item de indexar(): (nome, pontos, comprimentos acumulados, peso).
        rng: Gerador random.Random.
    """
    nome, pts, acum, _ = via
    d = rng.uniform(0, acum[-1])
    for i in range(len(pts) - 1):
        if acum[i + 1] >= d:
            t = (d - acum[i]) / max(acum[i + 1] - acum[i], 1e-9)
            return nome, pts[i][0] + t * (pts[i + 1][0] - pts[i][0]), pts[i][1] + t * (pts[i + 1][1] - pts[i][1])
    return nome, pts[-1][0], pts[-1][1]


def ajustar(con, por_bairro, seed=1746):
    """Põe cada chamado sintético sobre uma via do seu bairro e devolve (atualizados, sem via no bairro).

    Cria a coluna precisao se faltar. Para cada chamado com origem "sintetico", sorteia uma via do
    bairro com probabilidade proporcional ao peso e um ponto nela; grava lat, lon, logradouro (só o
    nome da rua) e precisao = "osm_rua" e faz commit. Chamado de bairro sem via fica como estava.

    Args:
        con: Conexão aberta com base1746.db.
        por_bairro: Saída de indexar().
        seed: Semente do sorteio.
    """
    if "precisao" not in {r[1] for r in con.execute("PRAGMA table_info(chamados)")}:
        con.execute("ALTER TABLE chamados ADD COLUMN precisao TEXT")
    rng = random.Random(seed)
    pesos = {b: [v[3] for v in vs] for b, vs in por_bairro.items()}
    ups, sem = [], 0
    for prot, bairro in con.execute("SELECT protocolo,bairro FROM chamados WHERE origem='sintetico'").fetchall():
        vs = por_bairro.get(bairro)
        if not vs:
            sem += 1; continue
        nome, lat, lon = ponto_na_via(rng.choices(vs, weights=pesos[bairro])[0], rng)
        ups.append((round(lat, 6), round(lon, 6), nome, prot))
    con.executemany("UPDATE chamados SET lat=?,lon=?,logradouro=?,precisao='osm_rua' WHERE protocolo=?", ups)
    con.commit()
    return len(ups), sem


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--fixture"); ap.add_argument("--db", default="base1746.db"); a = ap.parse_args()
    vias = carregar_vias(a.fixture)
    por = indexar(vias)
    print(f"{len(vias)} vias nomeadas; {sum(len(v) for v in por.values())} associadas a {len(por)} bairros")
    con = sqlite3.connect(a.db)
    ok, sem = ajustar(con, por)
    print(f"chamados posicionados em ruas reais: {ok:,} | sem rua no bairro (mantidos): {sem:,}")
    os.makedirs("data", exist_ok=True)
    cur = con.execute("SELECT * FROM chamados WHERE origem='sintetico'")
    with gzip.open("data/chamados_1746_SINTETICOS_ruas_osm.csv.gz", "wt", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh); w.writerow([c[0] for c in cur.description]); w.writerows(cur)
    print("exportado: data/chamados_1746_SINTETICOS_ruas_osm.csv.gz")
