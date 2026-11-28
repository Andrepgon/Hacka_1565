"""Gera a base SQLite do MVP: catálogo real-inspirado + chamados SINTÉTICOS.

Todos os chamados gerados aqui têm origem='sintetico' e protocolo 'SYN-...'.
NÃO são dados reais do 1746. Para dados reais, ver carregar_dados_reais.py (não testado com o arquivo oficial).

Uso: python3 gerar_base.py [N_chamados]   (padrão 250000)

Cria (ou recria do zero) base1746.db no diretório atual com as tabelas orgaos, subtipos, bairros,
chamados e mensagens_teste. É o primeiro passo da cadeia que alimenta o site (depois vêm
gerar_ocorrencias.py, corrigir_mar.py e ../site/build.py). No fim exporta cada tabela para
data/<tabela>.csv: a pasta data/ precisa existir, senão o script para com erro depois de já ter
gravado o banco.

O volume de cada subtipo varia com chuva (meses e 14 dias de tempestade sorteados), verão, fim de
semana e hora do dia; cada bairro tem um peso por população, viés da AP (Área de Planejamento) e
ruído; cada órgão tem uma eficiência sorteada que muda a duração do atendimento. Semente fixa (1746).
"""
import csv
import json
import sqlite3
import sys
import random
from datetime import date, datetime, timedelta

import numpy as np

from catalogo import ORGAOS, SUBTIPOS
from bairros import BAIRROS

DB = "base1746.db"
SEED = 1746
INICIO, FIM = date(2025, 1, 1), date(2026, 11, 27)
# Instante de referência: chamados cuja duração simulada passa dele continuam em aberto.
AGORA = datetime(2026, 11, 28, 8, 0)

SCHEMA = """
DROP TABLE IF EXISTS orgaos; DROP TABLE IF EXISTS subtipos; DROP TABLE IF EXISTS bairros;
DROP TABLE IF EXISTS chamados; DROP TABLE IF EXISTS mensagens_teste;
CREATE TABLE orgaos(sigla TEXT PRIMARY KEY, nome TEXT, externo INTEGER, contato TEXT);
CREATE TABLE subtipos(id INTEGER PRIMARY KEY, categoria TEXT, tipo TEXT, subtipo TEXT, orgao TEXT,
  prazo_dias INTEGER, urgencia INTEGER, palavras_chave TEXT, frases TEXT, externo INTEGER);
CREATE TABLE bairros(id INTEGER PRIMARY KEY, nome TEXT, ap INTEGER, regiao TEXT, lat REAL, lon REAL, pop_mil REAL);
CREATE TABLE chamados(
  protocolo TEXT PRIMARY KEY, data_abertura TEXT, hora INTEGER, canal TEXT,
  categoria TEXT, tipo TEXT, subtipo_id INTEGER, subtipo TEXT, orgao TEXT,
  bairro TEXT, ap INTEGER, regiao TEXT, logradouro TEXT, lat REAL, lon REAL,
  descricao TEXT, status TEXT, data_encerramento TEXT, prazo_dias INTEGER, urgencia INTEGER,
  no_prazo INTEGER, origem TEXT, confianca REAL, resposta_cidadao TEXT);
CREATE TABLE mensagens_teste(id INTEGER PRIMARY KEY, texto TEXT, subtipo_id INTEGER, subtipo TEXT, orgao TEXT);
CREATE INDEX ix_ch_data ON chamados(data_abertura); CREATE INDEX ix_ch_sub ON chamados(subtipo_id);
CREATE INDEX ix_ch_bairro ON chamados(bairro); CREATE INDEX ix_ch_orgao ON chamados(orgao);
CREATE INDEX ix_ch_status ON chamados(status);
"""

NOMES_RUA = """Barão de Mesquita;General Osório;Visconde de Pirajá;Conde de Bonfim;Dias da Cruz;Souza Franco;
Teodoro da Silva;Haddock Lobo;Voluntários da Pátria;Real Grandeza;Bento Ribeiro;Ministro Edgard Romero;
Capitão Menezes;Cândido Benício;Francisco Real;Marechal Rondon;Padre Nóbrega;Santa Luzia;São Francisco Xavier;
Uruguai;Mariz e Barros;Maxwell;Pereira Nunes;Almirante Baltazar;Garcia D'Ávila;Nossa Senhora de Copacabana;
Paulo de Frontin;Lauro Müller;Augusto Severo;Humaitá;Jardim Botânico;Pinheiro Machado;Marquês de Abrantes;
Siqueira Campos;Sá Ferreira;João Vicente;Ernani Cardoso;Carolina Machado;Clara Nunes;Ipiranga;Itapiru;
Cardoso de Morais;Aristides Lobo;Pedro Américo;Silva Rabelo;Teixeira de Melo;Bela;Bom Pastor;Oito de Dezembro;
Joaquim Meier;Dois de Maio;Lins de Vasconcelos;Joana Angélica;Alfredo Ceschiatti;Coronel Tamarindo;Anita Garibaldi;
Prefeito Olímpio de Melo;Santa Alexandrina;Mem de Sá;Frei Caneca;do Catete;das Laranjeiras;Senador Vergueiro;
Vinte e Quatro de Maio;Maranhão;Guaporé;Cesário de Melo;Manuel Vieira;da Paz;das Palmeiras;do Sol;das Acácias""".replace("\n", "").split(";")
NOMES_RUA = [n.strip() for n in NOMES_RUA if n.strip()]

# Canais e participação inicial; main() faz o WhatsApp crescer e o telefone cair ao longo do período.
CANAIS = (["WhatsApp", "Aplicativo 1746", "Telefone 1746", "Portal 1746", "Van/Agência 1746"],
          [.36, .24, .22, .14, .04])
# Peso de cada status. Os 5 primeiros valem para chamado encerrado; os 3 últimos, para chamado em aberto.
RESP_STATUS = {
    "Fechado com solução": .52, "Fechado com providências": .14, "Fechado com informação": .05,
    "Sem possibilidade de atendimento": .06, "Não constatado": .05, "Em andamento": .10, "Pendente": .03, "Aberto": .05,
}

# Subtipos que sobem com chuva, no verão, no fim de semana e à noite (ver sazonal() e _hora_p()).
CHUVA = {"Queda de árvore ou galho grande", "Árvore com risco de queda", "Alagamento ou enchente", "Bueiro ou galeria entupido",
         "Risco de deslizamento ou queda de encosta", "Imóvel com risco de desabamento", "Vistoria de imóvel após chuva ou evento",
         "Fiação exposta ou cabo caído", "Falta de energia elétrica", "Limpeza de rio, canal ou córrego (assoreamento, lixo)",
         "Tampão de bueiro faltando, afundado ou quebrado", "Remoção de resíduos de poda"}
VERAO = {"Foco de mosquito (dengue, zika, chikungunya)", "Limpeza de praia, areia e calçadão", "Resgate de animal silvestre",
         "Perturbação do sossego (som alto, festas, bares)", "Aglomeração ou evento irregular", "Pragas urbanas (baratas, escorpiões, pombos, caramujos)"}
FDS = {"Perturbação do sossego (som alto, festas, bares)", "Aglomeração ou evento irregular", "Limpeza de praia, areia e calçadão",
       "Remoção de resíduos em vias públicas"}
NOITE = {"Perturbação do sossego (som alto, festas, bares)", "Violência ou crime em andamento", "Luminária acesa durante o dia"}


def sazonal(sub, d, tempestade):
    """Devolve o fator que multiplica o volume do subtipo no dia.

    Subtipos de CHUVA: fator por mês (dez 1,6; jan 2,0; fev 1,5; mar 2,2; abr 1,7; mai 0,9; demais
    0,55), × 6 no dia de tempestade e × 2,8 nos dois dias seguintes. VERAO: fator por mês (dez a abr
    maior, demais 0,8). Aglomeração em fevereiro e março: × 1,6. Sábado e domingo: × 1,5 para FDS e
    × 0,6 para os demais.

    Args:
        sub: Subtipo do catálogo.
        d: Dia (date).
        tempestade: Conjunto de dias de tempestade sorteados.
    """
    m = d.month
    f = 1.0
    if sub["subtipo"] in CHUVA:
        f *= {12: 1.6, 1: 2.0, 2: 1.5, 3: 2.2, 4: 1.7, 5: .9}.get(m, .55)
        if d in tempestade:
            f *= 6.0
        elif d - timedelta(days=1) in tempestade or d - timedelta(days=2) in tempestade:
            f *= 2.8
    if sub["subtipo"] in VERAO:
        f *= {12: 1.4, 1: 1.7, 2: 1.8, 3: 1.4, 4: 1.1}.get(m, .8)
    if sub["subtipo"].startswith("Aglomeração") and m in (2, 3):
        f *= 1.6
    if d.weekday() >= 5:
        f *= 1.5 if sub["subtipo"] in FDS else .6
    return f


def build_prob_bairro(sub, rng):
    """Devolve a probabilidade de cada bairro receber um chamado do subtipo, na ordem de BAIRROS.

    Peso = população × viés da AP do subtipo × ruído lognormal (cria pontos quentes por subtipo),
    normalizado para somar 1.

    Args:
        sub: Subtipo do catálogo.
        rng: Gerador numpy (np.random.Generator).
    """
    w = np.array([b[5] * sub["vies"].get(f"AP{b[1]}", 1.0) for b in BAIRROS], float)
    hot = rng.lognormal(0, 0.55, len(BAIRROS))
    w = w * hot
    return w / w.sum()


def descricao(sub, bairro, rng):
    """Devolve uma descrição sintética do chamado, a partir de uma frase de exemplo do subtipo.

    Em 25% dos casos a frase vai para minúsculas sem ponto final; em 10%, perde alguns acentos.
    Depois ganha um complemento sorteado (às vezes vazio, às vezes citando o bairro).

    Args:
        sub: Subtipo do catálogo.
        bairro: Nome do bairro.
        rng: Gerador random.Random.
    """
    base = rng.choice(sub["frases"])
    r = rng.random()
    if r < .25:
        base = base.lower().rstrip(".")
    elif r < .35:
        base = base.replace("á", "a").replace("ã", "a").replace("ç", "c").replace("é", "e").replace("ó", "o")
    add = rng.choice(["", "", f" Fica no bairro {bairro}.", f" Aqui em {bairro}.", " Já liguei antes e nada.",
                      " Urgente!", " Há mais de uma semana assim.", " Segue foto.", " Perto do ponto de ônibus.", " Em frente ao mercado."])
    return (base + add).strip()


def main(n_total=250_000):
    """Gera base1746.db com catálogo, bairros, chamados sintéticos e mensagens de teste, e exporta os CSV.

    Cada chamado sintético recebe protocolo "SYN-AAAAMMDD-NNNNNN", origem "sintetico", ponto
    sorteado em volta do centroide do bairro (dispersão do bairro), logradouro inventado e status.
    Subtipo externo fica "Encaminhado (externo)". Os demais ficam encerrados quando a duração
    simulada termina antes de AGORA; senão ficam em aberto.
    Imprime um resumo no fim.

    Args:
        n_total: Número esperado de chamados (o sorteio por dia é de Poisson, então o total varia).

    Raises:
        FileNotFoundError: A pasta data/ não existe (na exportação dos CSV, depois do commit).
    """
    random.seed(SEED)
    rng = np.random.default_rng(SEED)
    py_rng = random.Random(SEED)

    # eficiência por órgão (0,35 a 0,97): quanto maior, menor a duração simulada do atendimento
    efic = {s: float(np.clip(rng.normal(.78, .12), .35, .97)) for s in ORGAOS}

    dias = [INICIO + timedelta(days=i) for i in range((FIM - INICIO).days + 1)]
    tempestade = set(py_rng.sample([d for d in dias if d.month in (12, 1, 2, 3, 4)], 14))

    pesos_sub = np.array([s["peso"] for s in SUBTIPOS], float)
    prob_b = [build_prob_bairro(s, rng) for s in SUBTIPOS]
    # volume diário relativo: dia útil 1,0, fim de semana 0,62, com alta linear de até 15% ao longo do período
    vol = np.array([(1.0 if d.weekday() < 5 else .62) * (1 + .15 * (i / len(dias))) for i, d in enumerate(dias)])
    vol = vol / vol.sum() * n_total
    contagens = rng.poisson(vol)

    con = sqlite3.connect(DB)
    con.executescript(SCHEMA)
    con.executemany("INSERT INTO orgaos VALUES(?,?,?,?)", [(k, *v) for k, v in ORGAOS.items()])
    con.executemany("INSERT INTO subtipos VALUES(?,?,?,?,?,?,?,?,?,?)", [
        (s["id"], s["categoria"], s["tipo"], s["subtipo"], s["orgao"], s["prazo_dias"], s["urgencia"],
         "|".join(s["palavras_chave"]), "|".join(s["frases"]), s["externo"]) for s in SUBTIPOS])
    con.executemany("INSERT INTO bairros VALUES(?,?,?,?,?,?,?)", [(i + 1, b[0], b[1], b[2], b[3], b[4], b[5]) for i, b in enumerate(BAIRROS)])

    status_nomes = list(RESP_STATUS)
    status_p = np.array(list(RESP_STATUS.values())); status_p /= status_p.sum()
    canais, canal_p = CANAIS
    canal_p = np.array(canal_p) / sum(canal_p)

    rows, seq = [], 0
    for d, n in zip(dias, contagens):
        if n == 0:
            continue
        w = np.array([pesos_sub[i] * sazonal(s, d, tempestade) for i, s in enumerate(SUBTIPOS)])
        w /= w.sum()
        subs = rng.choice(len(SUBTIPOS), size=n, p=w)
        # canal: WhatsApp sobe de 0,22 para 0,52 e telefone cai de 0,30 para 0,16 ao longo do período (antes de normalizar)
        frac = (d - INICIO).days / len(dias)
        cp = canal_p.copy(); cp[0] = .22 + .30 * frac; cp[2] = max(.08, .30 - .14 * frac); cp /= cp.sum()
        canais_d = rng.choice(len(canais), size=n, p=cp)
        for si, ci in zip(subs, canais_d):
            s = SUBTIPOS[si]
            bi = rng.choice(len(BAIRROS), p=prob_b[si])
            b = BAIRROS[bi]
            lat = b[3] + rng.normal(0, b[6]); lon = b[4] + rng.normal(0, b[6])
            hora = int(rng.choice(24, p=_hora_p(s["subtipo"] in NOITE)))
            seq += 1
            prot = f"SYN-{d:%Y%m%d}-{seq:06d}"
            tipo_via = "Estrada" if (b[1] >= 4 and py_rng.random() < .25) else ("Avenida" if py_rng.random() < .15 else "Rua")
            logr = f"{tipo_via} {py_rng.choice(NOMES_RUA)}, {py_rng.randint(1, 1800)}"
            aberta = datetime(d.year, d.month, d.day, hora, py_rng.randint(0, 59))
            idade = (AGORA - aberta).total_seconds() / 86400
            prazo = s["prazo_dias"]
            if s["externo"]:
                status, enc, no_prazo = "Encaminhado (externo)", aberta + timedelta(minutes=py_rng.randint(1, 5)), 1
            else:
                dur = max(.02, prazo * rng.lognormal(np.log(max(.35, 1.15 - efic[s["orgao"]] * .6)), .55)) if prazo else .1
                if dur < idade:
                    st = status_nomes[rng.choice(5, p=status_p[:5] / status_p[:5].sum())]
                    enc = aberta + timedelta(days=dur)
                    status = st
                    no_prazo = int(dur <= max(prazo, 1))
                else:
                    status = status_nomes[5 + rng.choice(3, p=status_p[5:] / status_p[5:].sum())]
                    enc = None
                    no_prazo = int(idade <= max(prazo, 1)) if idade <= max(prazo, 1) else 0
            rows.append((
                prot, d.isoformat(), hora, canais[ci], s["categoria"], s["tipo"], s["id"], s["subtipo"], s["orgao"],
                b[0], b[1], b[2], logr, round(float(lat), 6), round(float(lon), 6),
                descricao(s, b[0], py_rng), status, enc.isoformat(timespec="minutes") if enc else None,
                prazo, s["urgencia"], no_prazo, "sintetico", None, None))
    con.executemany("INSERT INTO chamados VALUES(" + ",".join("?" * 24) + ")", rows)

    # conjunto rotulado de mensagens para avaliar o classificador (hold-out das frases)
    msgs = []
    for s in SUBTIPOS:
        for f in s["frases"]:
            msgs.append((f, s["id"], s["subtipo"], s["orgao"]))
            msgs.append((f.lower().rstrip("."), s["id"], s["subtipo"], s["orgao"]))
            msgs.append((f"oi, {f.lower()} por favor ajudem", s["id"], s["subtipo"], s["orgao"]))
    con.executemany("INSERT INTO mensagens_teste(texto,subtipo_id,subtipo,orgao) VALUES(?,?,?,?)", msgs)
    con.commit()

    for t in ("orgaos", "subtipos", "bairros", "chamados", "mensagens_teste"):
        cur = con.execute(f"SELECT * FROM {t}")
        cols = [c[0] for c in cur.description]
        with open(f"data/{t}.csv", "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh); w.writerow(cols); w.writerows(cur)
    print(f"chamados sintéticos: {len(rows):,} | subtipos {len(SUBTIPOS)} | bairros {len(BAIRROS)} | órgãos {len(ORGAOS)} | msgs teste {len(msgs)}")
    con.close()


# Peso relativo de cada hora (0 a 23 h): _H para subtipos comuns, _HN para os de NOITE.
_H = np.array([1, .6, .4, .3, .3, .6, 1.5, 3, 5, 6, 6.5, 6, 5.5, 5.5, 5.5, 5, 4.5, 4, 3.5, 3, 2.5, 2, 1.5, 1.2])
_HN = np.array([4, 3.5, 3, 2.5, 1.5, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1.2, 1.5, 2, 3, 4, 5, 5.5, 5])


def _hora_p(noite):
    """Devolve as 24 probabilidades de hora de abertura (somam 1); noite verdadeiro usa o perfil noturno."""
    h = _HN if noite else _H
    return h / h.sum()


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 250_000)
