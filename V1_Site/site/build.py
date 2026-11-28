"""Gera olho_na_pista.html, o site num arquivo só, a partir de template.html e da base sintética.

    python build.py        (na pasta V1_Site/site)

Troca cada marcador de template.html (/*LEAFLET_CSS*/, /*LEAFLET_JS*/, /*HEAT_JS*/,
/*MAPLIBRE_JS*/, /*MAPLIBRE_CSS*/, /*MLLEAF_JS*/, /*CHART_JS*/, /*LOGO*/, /*LAND*/, /*DATA*/) pelo
conteúdo das bibliotecas de ../mvp1746/static/vendor/, de logo.b64, de land_dots.json e dos dados.
Os dados saem das tabelas bairros e ocorrencias de ../mvp1746/base1746.db, que não está no git e
é gerada por gerar_base.py, gerar_ocorrencias.py e corrigir_mar.py (ver V1_Site/README.md). As
ocorrências são sintéticas; os bairros têm nome real e centro aproximado.

O marcador /*DATA*/ vira o objeto D, compacto para caber no HTML:
    DIA0, NDIAS: primeiro dia e número de dias do período.
    B: bairros como [nome, ap, lat, lon], com o centro trocado pela ocorrência mais perto da média.
    SUB: combinações [subtipo, categoria, orgao_sugerido] que aparecem, em ordem alfabética.
    CAT: categorias da mais frequente para a menos frequente.
    ST, FO: listas fixas de status e de fontes. M: meses (AAAA-MM) da primeira detecção.
    P: uma lista por ocorrência, com índices para essas listas:
        [lat, lon, i_SUB, i_ST, i_FO, score em %, i_B, i_M, raio_m, passagens_total,
         passagens_com_sinal, dia da primeira detecção, dia da última detecção]
    (dias contados a partir de DIA0).

NDIAS vai do menor ao maior primeira_vez_em: o d1 calculado com ultima_vez_em é sobrescrito na
mesma linha. O dia da última detecção é cortado em NDIAS - 1. Um status fora de ST ou uma fonte
fora de FO levanta ValueError. Sem o arquivo base1746.db, o sqlite3 cria um vazio e a primeira
consulta falha com sqlite3.OperationalError.
"""
import json, os, sqlite3
AQUI=os.path.dirname(os.path.abspath(__file__)); os.chdir(AQUI)
V="../mvp1746/static/vendor/"
c=sqlite3.connect("../mvp1746/base1746.db")
B=list(c.execute("select nome,ap,lat,lon from bairros order by id"))
# centro da bolha = a ocorrência (em terra) mais próxima da média do bairro, para a bolha nunca cair no mar
_pts={}
for n,la,lo in c.execute("select bairro,lat,lon from ocorrencias"): _pts.setdefault(n,[]).append((la,lo))
def _centro(b):
    """Devolve o bairro com o centro trocado pela ocorrência mais perto da média das ocorrências dele.

    Args:
        b: linha (nome, ap, lat, lon) da tabela bairros.

    Returns:
        (nome, ap, lat, lon) com o novo centro, ou `b` sem mudança se o bairro não tem ocorrência.
    """
    p=_pts.get(b[0])
    if not p: return b
    ml=sum(x[0] for x in p)/len(p); mo=sum(x[1] for x in p)/len(p)
    la,lo=min(p,key=lambda x:(x[0]-ml)**2+(x[1]-mo)**2)
    return (b[0],b[1],la,lo)
B=[_centro(b) for b in B]; bi={b[0]:i for i,b in enumerate(B)}
rows=c.execute("select lat,lon,subtipo,categoria,orgao_sugerido,status,fontes,score,bairro,substr(primeira_vez_em,1,7),raio_m,passagens_total,passagens_com_sinal,substr(primeira_vez_em,1,10),substr(ultima_vez_em,1,10) from ocorrencias").fetchall()
SUB=sorted({(r[2],r[3],r[4]) for r in rows}); si={s:i for i,s in enumerate(SUB)}
CAT=[k for k,_ in sorted(((x,sum(1 for r in rows if r[3]==x)) for x in {r[3] for r in rows}),key=lambda t:-t[1])]
ST=["nova","persistente","sumiu"]; FO=["camera","acelerometro","ambos"]
M=sorted({r[9] for r in rows}); mi={m:i for i,m in enumerate(M)}
from datetime import date
d0=min(date.fromisoformat(r[13]) for r in rows);d1=max(date.fromisoformat(r[14]) for r in rows);d1=max(date.fromisoformat(r[13]) for r in rows);ND=(d1-d0).days+1
P=[[round(r[0],5),round(r[1],5),si[(r[2],r[3],r[4])],ST.index(r[5]),FO.index(r[6]),int(round(r[7]*100)),bi[r[8]],mi[r[9]],r[10],r[11],r[12],(date.fromisoformat(r[13])-d0).days,min(ND-1,(date.fromisoformat(r[14])-d0).days)] for r in rows]
D=dict(DIA0=d0.isoformat(),NDIAS=ND,B=[list(b) for b in B],SUB=[list(s) for s in SUB],CAT=CAT,ST=ST,FO=FO,M=M,P=P)
h=open("template.html",encoding="utf-8").read()
for k,v in {"/*LEAFLET_CSS*/":open(V+"leaflet.css").read(),"/*LEAFLET_JS*/":open(V+"leaflet.js").read(),"/*HEAT_JS*/":open(V+"leaflet-heat.js").read(),"/*MAPLIBRE_JS*/":open(V+"maplibre-gl.js").read(),"/*MAPLIBRE_CSS*/":open(V+"maplibre-gl.css").read(),"/*MLLEAF_JS*/":open(V+"leaflet-maplibre-gl.js").read(),
            "/*CHART_JS*/":open(V+"chart.umd.min.js").read(),"/*LOGO*/":open("logo.b64").read(),"/*LAND*/":open("land_dots.json").read(),"/*DATA*/":json.dumps(D,ensure_ascii=False,separators=(",",":"))}.items():
    h=h.replace(k,v)
open("olho_na_pista.html","w",encoding="utf-8").write(h); print(len(h)//1024,"KB",len(P),"ocorrências")
