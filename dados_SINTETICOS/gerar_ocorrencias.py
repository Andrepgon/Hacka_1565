"""Gera a tabela `ocorrencias` (schema do pós-dado) a partir dos chamados SINTÉTICOS já existentes.

Tudo é SIMULADO (simulado=true): passagens, sinais, confiança, evidências e URLs de imagem são inventados.
lat/lon/logradouro herdam a posição APROXIMADA dos chamados sintéticos (NÃO é a camada oficial de ruas da Prefeitura).
Mantém só subtipos que uma câmera/acelerômetro em veículo poderia observar na via (ver EXCLUIDOS).
Uso: python3 gerar_ocorrencias.py [N=100000]
"""
import csv, gzip, json, math, random, re, sqlite3, sys
from datetime import datetime, timedelta, timezone

import numpy as np

N = int(sys.argv[1]) if len(sys.argv) > 1 else 100_000
SEED = 1746
SNAP = datetime(2026, 11, 28, 8, 0)            # instante da última rodada simulada do pipeline
TZ = timezone(timedelta(hours=-3))

CAT_EXCL = {"Segurança e Crimes (encaminhamento)", "Assistência Social", "Saúde e Vigilância Sanitária"}
EXCLUIDOS = {  # não observáveis da via por veículo (ou envolvem pessoas/serviços/pedidos)
    "Coleta domiciliar não realizada", "Coleta seletiva não realizada",
    "Reclamação de linha de ônibus (atraso, lotação, itinerário)", "Reclamação de motorista ou cobrador de ônibus",
    "Ocorrência no BRT (estação, veículo, atraso)", "Transporte irregular (van, moto-táxi, lotação)",
    "Semáforo ou travessia sem tempo para pedestres", "Solicitação de lombada ou redutor de velocidade",
    "Perturbação do sossego (som alto, festas, bares)", "Aglomeração ou evento irregular", "Estabelecimento funcionando sem licença ou fora do horário",
    "Guardador de carro irregular (flanelinha)", "Fiscalização de comércio ambulante", "Feira livre irregular",
    "Ocupação irregular de terreno ou área pública (invasão)", "Falta de água", "Vazamento de gás", "Falta de energia elétrica",
    "Instalação de iluminação em via, praça ou quadra", "Vistoria de imóvel após chuva ou evento", "Sirene de alerta com defeito ou ausente",
    "Pedido de obra pública ou infraestrutura (informação e solicitação)", "Plantio de árvore", "Resgate de animal silvestre", "Maus-tratos a animais",
    "Reclamação de escola ou creche municipal (estrutura, merenda, falta de professor)", "Solicitação de vaga em creche ou escola municipal",
    "Reclamação de consumo, preço abusivo ou propaganda enganosa", "Fiscalização de obra em comunidade ou AEIS",
}
ACEL = {"Reparo de buraco, deformação ou afundamento na pista", "Tampão de bueiro faltando, afundado ou quebrado",
        "Fiscalização de obras de concessionárias", "Pavimentação de rua sem asfalto", "Reparo de ponte, passarela ou viaduto"}
_PREF = re.compile(r"^(reparo de |remoção de |fiscalização de |retirada de |limpeza de |manutenção de |poda de |queda de |risco de |capina e )", re.I)


def objeto(sub):
    s = _PREF.sub("", sub)
    s = re.sub(r"\s*\(.*?\)", "", s)
    s = re.split(r",| ou ", s)[0]
    return s[:45].rstrip(" ,").lower()


def main():
    rng = np.random.default_rng(SEED); py = random.Random(SEED)
    con = sqlite3.connect("base1746.db")
    rows = con.execute("""SELECT c.protocolo,c.data_abertura,c.hora,c.subtipo_id,c.subtipo,c.categoria,c.orgao,c.lat,c.lon,c.logradouro,c.bairro,c.ap,c.prazo_dias
                          FROM chamados c WHERE c.origem='sintetico'""").fetchall()
    rows = [r for r in rows if r[5] not in CAT_EXCL and r[4] not in EXCLUIDOS]
    print("candidatos observáveis:", len(rows), "| subtipos:", len({r[3] for r in rows}))
    if len(rows) > N:
        rows = [rows[i] for i in sorted(rng.choice(len(rows), N, replace=False))]
    rows.sort(key=lambda r: (r[1], r[2]))

    out, seq_dia = [], {}
    for prot, dia, hora, sid, sub, cat, org, lat, lon, logr, bairro, ap, prazo in rows:
        primeira = datetime.fromisoformat(dia) + timedelta(hours=int(hora), minutes=py.randint(0, 59))
        # persistência (dias) com cauda longa; buracos/entulho demoram mais para sumir
        mediana = max(prazo, 2) * 8 + 15
        dur = float(rng.lognormal(math.log(mediana), 1.6))
        ultima = primeira + timedelta(days=dur)
        if ultima < SNAP - timedelta(days=1):
            status = "sumiu"
            ref = min(SNAP, ultima + timedelta(days=py.choice([1, 1, 1, 2])))
        else:
            ultima = max(primeira, SNAP - timedelta(hours=float(rng.uniform(0, 20))))
            status = "nova" if primeira >= SNAP - timedelta(days=2) else "persistente"
            ref = SNAP
        dias_obs = max((ultima - primeira).total_seconds() / 86400, 0.05)

        # fontes
        if sub in ACEL:
            fontes = py.choices(["ambos", "camera", "acelerometro"], [55, 30, 15])[0]
        else:
            fontes = "camera"
        # passagens (veículos com sensores passando pelo ponto)
        total = 2 + int(rng.poisson(float(rng.lognormal(-0.4, 0.5)) * min(dias_obs, 30) * (1.6 if ap <= 2 else 1.0)))
        total = min(total, 250)
        taxa = float(np.clip(rng.beta(7, 2.5), .3, 1.0))
        com_sinal = max(1, min(total, int(round(total * taxa))))
        veic = max(1, min(total, int(round(total * float(rng.uniform(.45, .95))))))
        linhas = max(1, min(veic, int(round(veic * float(rng.uniform(.25, .7))))))
        # sinais
        conf = None if fontes == "acelerometro" else round(float(np.clip(rng.beta(6, 2) * (1.0 if fontes == "camera" else 1.05), .35, .99)), 2)
        inten = None if fontes == "camera" else round(float(np.clip(rng.lognormal(math.log(1.0), .35), .3, 3.5)), 1)
        base = (0.6 * conf if conf is not None else 0) + (0.25 * min(inten / 2, 1) if inten is not None else 0)
        peso_c = 0.6 if fontes == "camera" else (0.25 if fontes == "acelerometro" else 0.85)
        score = round(float(np.clip((base + 0.15 * com_sinal / total) / (0.6 * (conf is not None) + 0.25 * (inten is not None) + 0.15) , 0, .99)), 2)
        frames = int(rng.poisson(3)) + 1
        k = com_sinal
        obj = objeto(sub)
        if fontes == "ambos":
            motivo = f"{k} de {total} passagens com impacto vertical; câmera viu {obj} em {frames} quadros"
        elif fontes == "acelerometro":
            motivo = f"{k} de {total} passagens com impacto vertical (pico {inten:.1f} g); sem confirmação visual"
        else:
            motivo = f"câmera viu {obj} em {k} de {total} passagens ({frames * k} quadros)"
        # raio de incerteza
        raio = int(np.clip(rng.normal(14 if fontes == "camera" else (28 if fontes == "acelerometro" else 11), 4), 5, 45))
        # id e evidências
        d8 = primeira.strftime("%Y%m%d")
        seq_dia[d8] = seq_dia.get(d8, 0) + 1
        oid = f"OC-{d8}-{seq_dia[d8]:04d}"
        n_ev = min(5, max(1, k))
        caps = [f"CAP-{d8}-{py.randint(0, 999999):06d}" for _ in range(n_ev)] if fontes != "acelerometro" else []
        evs = [f"EVT-{d8}-{py.randint(0, 999999):06d}" for _ in range(n_ev)] if fontes != "camera" else []
        evid = {"capturas": caps, "eventos_acelerometro": evs, "chamado_sintetico_relacionado": prot}
        img = f"https://simulado.invalid/capturas/{caps[0]}.jpg" if caps else None
        versao = "sim-1.0.0" if primeira < datetime(2026, 3, 1) else ("sim-1.1.0" if primeira < datetime(2026, 8, 1) else "sim-1.2.0")
        out.append((oid, ref.date().isoformat(), status, sid, sub, cat, org, lat, lon, raio, logr, bairro, ap, fontes,
                    total, com_sinal, veic, linhas, conf, inten, score, motivo, json.dumps(evid, ensure_ascii=False), img,
                    primeira.replace(tzinfo=TZ).isoformat(timespec="seconds"), ultima.replace(tzinfo=TZ).isoformat(timespec="seconds"),
                    "true", versao))

    cols = ["id", "data_referencia", "status", "subtipo_id", "subtipo", "categoria", "orgao_sugerido", "lat", "lon", "raio_m", "logradouro", "bairro", "ap",
            "fontes", "passagens_total", "passagens_com_sinal", "veiculos_distintos", "linhas_distintas", "confianca_visao", "intensidade_sinal", "score",
            "motivo", "evidencias", "imagem_principal_url", "primeira_vez_em", "ultima_vez_em", "simulado", "versao_pipeline"]
    con.execute("DROP TABLE IF EXISTS ocorrencias")
    con.execute("CREATE TABLE ocorrencias(" + ",".join(f"{c}" for c in cols) + ")")
    con.executemany("INSERT INTO ocorrencias VALUES(" + ",".join("?" * len(cols)) + ")", out)
    con.commit()
    with gzip.open("data/ocorrencias_SINTETICAS.csv.gz", "wt", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh); w.writerow(cols); w.writerows(out)
    print(len(out), "ocorrências ->", "data/ocorrencias_SINTETICAS.csv.gz")


if __name__ == "__main__":
    main()
