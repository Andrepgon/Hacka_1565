"""Gera mapa interativo HTML (1 arquivo): bolhas por bairro + CADA OCORRÊNCIA individual ao dar zoom (>=15).

Uso: python3 gerar_mapa.py [--db base1746.db] [--saida mapa_interativo_DADOS_SINTETICOS.html]
Se rodou ruas_reais.py, os pontos estão sobre ruas reais do OSM; senão o mapa avisa que são aproximados.
O aviso de "ruas reais" aparece quando pelo menos metade dos chamados tem precisao = "osm_rua".

É do MVP v0: o site atual é montado por ../site/build.py a partir de ../site/template.html.
Lê bairros, subtipos e chamados de --db e, pelo caminho relativo, mapa_template.html e
static/vendor/leaflet.*; por isso roda de dentro de mvp1746/. Os chamados entram pelo campo
chamados.subtipo_id, que precisa existir na tabela subtipos.

Dados embutidos no HTML (D), todos com índices em vez de nomes repetidos:
    B: bairros [nome, ap, lat, lon]; S: subtipos [id, categoria, subtipo, órgão];
    M: meses "AAAA-MM" em ordem; R: contagens [bairro, subtipo, mês, n];
    P: pontos [lat, lon, subtipo, mês, bairro, rua], em ordem de latitude (o mapa faz busca binária);
    RUAS: nomes de logradouro.
"""
import argparse, json, sqlite3

ap = argparse.ArgumentParser(); ap.add_argument("--db", default="base1746.db"); ap.add_argument("--saida", default="mapa_interativo_DADOS_SINTETICOS.html"); a = ap.parse_args()
c = sqlite3.connect(a.db)
B = list(c.execute("select nome,ap,lat,lon from bairros order by id")); S = list(c.execute("select id,categoria,subtipo,orgao from subtipos order by id"))
bi = {b[0]: i for i, b in enumerate(B)}; si = {s[0]: i for i, s in enumerate(S)}
M = sorted(r[0] for r in c.execute("select distinct substr(data_abertura,1,7) from chamados")); mi = {m: i for i, m in enumerate(M)}
cols = {r[1] for r in c.execute("pragma table_info(chamados)")}
exato = c.execute("select count(*) from chamados where precisao='osm_rua'").fetchone()[0] if "precisao" in cols else 0
total = c.execute("select count(*) from chamados").fetchone()[0]
ruas, rid, P = [], {}, []
for lat, lon, s, m, b, rua, prot, st in c.execute("select lat,lon,subtipo_id,substr(data_abertura,1,7),bairro,logradouro,protocolo,status from chamados where lat is not null order by lat"):
    r = rid.setdefault(rua or "", len(rid))
    if r == len(ruas): ruas.append(rua or "")
    P.append([round(lat, 5), round(lon, 5), si[s], mi[m], bi[b], r])
R = [[bi[b], si[s], mi[m], n] for b, s, m, n in c.execute("select bairro,subtipo_id,substr(data_abertura,1,7),count(*) from chamados group by 1,2,3")]
aviso = ("Pontos sobre RUAS REAIS (OSM) · ocorrências SINTÉTICAS" if exato >= total * .5 else "Dados SINTÉTICOS · posição APROXIMADA (não está em rua real; rode ruas_reais.py)")
D = dict(B=B, S=S, M=M, R=R, P=P, RUAS=ruas)
css = open("static/vendor/leaflet.css").read(); js = open("static/vendor/leaflet.js").read()
html = open("mapa_template.html", encoding="utf-8").read().replace("/*CSS*/", css).replace("/*JS*/", js).replace("/*AVISO*/", aviso).replace("/*DATA*/", json.dumps(D, ensure_ascii=False, separators=(",", ":")))
open(a.saida, "w", encoding="utf-8").write(html)
print(a.saida, len(html) // 1024, "KB;", len(P), "pontos;", "ruas reais:", exato)
