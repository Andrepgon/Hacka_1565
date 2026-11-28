"""Carrega um CSV REAL de chamados do 1746 (exportado do Data.Rio / datalake) na tabela `chamados`.

NÃO TESTADO com o arquivo oficial (a rede do ambiente de desenvolvimento não alcança o Data.Rio).
Por isso o mapeamento de colunas é por aliases e o script FALHA ALTO se faltar o essencial.
Uso: python3 carregar_dados_reais.py chamados_1746.csv [--limite 200000]

Grava em base1746.db do diretório atual, com protocolo "REAL-<id>" e origem "real". Nenhum outro
arquivo chama este script e nenhum teste o cobre.
"""
import csv, sqlite3, sys
from bairros import achar_bairro_texto, bairro_mais_proximo

# Campo interno -> nomes de coluna aceitos no CSV, na ordem de preferência.
ALIAS = {
    "data": ["data_inicio", "data_abertura", "data", "dt_inicio"],
    "subtipo": ["subtipo", "nome_subtipo"], "tipo": ["tipo", "nome_tipo"], "categoria": ["categoria"],
    "orgao": ["nome_unidade_organizacional", "orgao", "unidade_organizacional", "sigla_unidade_organizacional"],
    "bairro": ["bairro", "nome_bairro", "id_bairro"], "lat": ["latitude", "lat"], "lon": ["longitude", "lon", "lng"],
    "status": ["status", "tipo_situacao", "situacao"], "id": ["id_chamado", "protocolo", "id"],
    "logradouro": ["logradouro", "nome_logradouro", "endereco"], "fim": ["data_fim", "data_encerramento"],
}


def achar(cols, chave):
    """Devolve o primeiro nome de ALIAS[chave] presente nas colunas do CSV, ou None."""
    for a in ALIAS[chave]:
        if a in cols:
            return a
    return None


def main(path, limite=None):
    """Lê o CSV e insere cada linha na tabela chamados de base1746.db; imprime o mapeamento e o total.

    O bairro vem do centroide mais próximo quando a linha tem lat e lon; senão, da busca do nome na
    coluna de bairro. A hora sai dos caracteres 11 e 12 da data, quando a data tem hora. Linhas com
    protocolo repetido são ignoradas (INSERT OR IGNORE). subtipo_id, prazo e urgência ficam vazios.

    Args:
        path: Caminho do CSV (UTF-8, com ou sem BOM).
        limite: Número máximo de linhas a carregar, ou None para todas.

    Raises:
        SystemExit: Faltam as colunas de data, subtipo ou órgão.
        ValueError: Latitude ou longitude que não é número.
    """
    con = sqlite3.connect("base1746.db")
    rd = csv.DictReader(open(path, encoding="utf-8-sig"))
    m = {k: achar(rd.fieldnames, k) for k in ALIAS}
    print("mapeamento detectado:", m)
    faltam = [k for k in ("data", "subtipo", "orgao") if not m[k]]
    if faltam:
        sys.exit(f"colunas essenciais ausentes: {faltam}. Ajuste ALIAS em {__file__}")
    n = 0
    for r in rd:
        lat = float(r[m["lat"]]) if m["lat"] and r.get(m["lat"]) not in (None, "") else None
        lon = float(r[m["lon"]]) if m["lon"] and r.get(m["lon"]) not in (None, "") else None
        b = bairro_mais_proximo(lat, lon)[0] if lat and lon else (achar_bairro_texto(r.get(m["bairro"] or "", "")) or None)
        con.execute("""INSERT OR IGNORE INTO chamados(protocolo,data_abertura,hora,canal,categoria,tipo,subtipo,orgao,bairro,ap,regiao,
            logradouro,lat,lon,status,data_encerramento,origem) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (f"REAL-{r.get(m['id'] or '', n)}", r[m["data"]][:10], int(r[m["data"]][11:13] or 0) if len(r[m["data"]]) > 12 else 0,
             "1746", r.get(m["categoria"] or "", ""), r.get(m["tipo"] or "", ""), r[m["subtipo"]], r[m["orgao"]],
             b[0] if b else None, b[1] if b else None, b[2] if b else None, r.get(m["logradouro"] or ""), lat, lon,
             r.get(m["status"] or "", ""), r.get(m["fim"] or "") or None, "real"))
        n += 1
        if limite and n >= limite:
            break
    con.commit(); print("linhas carregadas:", n)


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[sys.argv.index("--limite") + 1]) if "--limite" in sys.argv else None)
