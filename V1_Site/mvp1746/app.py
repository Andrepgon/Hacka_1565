"""MVP 1746-WhatsApp: webhook + agente + registro + painel.

Rodar:   uvicorn app:app --reload --port 8000
Painel:  http://localhost:8000
Variáveis (opcionais): ANTHROPIC_API_KEY (agente LLM com visão), WHATSAPP_TOKEN, WHATSAPP_PHONE_ID,
WHATSAPP_VERIFY_TOKEN, WHATSAPP_APP_SECRET, SALT_TELEFONE, DB_PATH
"""
import base64
import hashlib
import hmac
import json
import os
import re
import sqlite3
import threading
from datetime import datetime, timedelta
from math import cos, radians, hypot

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import agente
from bairros import achar_bairro_texto, bairro_mais_proximo, dentro_do_rio
from catalogo import ORGAOS, SUBTIPOS

DB_PATH = os.getenv("DB_PATH", os.path.join(os.path.dirname(__file__), "base1746.db"))
SALT = os.getenv("SALT_TELEFONE", "troque-este-salt")
_lock = threading.Lock()
app = FastAPI(title="1746 WhatsApp Triagem (MVP)")
OUTBOX: list[dict] = []  # respostas "enviadas" quando não há credenciais do WhatsApp


def db():
    con = sqlite3.connect(DB_PATH, check_same_thread=False)
    con.row_factory = sqlite3.Row
    return con


def init_db():
    con = db()
    cols = {r["name"] for r in con.execute("PRAGMA table_info(chamados)")}
    if not cols:
        raise RuntimeError("Base não encontrada. Rode: python3 gerar_base.py")
    for nome, tipo in (("telefone_hash", "TEXT"), ("tem_foto", "INTEGER"), ("duplicado_de", "TEXT"), ("precisao", "TEXT"),
                       ("resumo", "TEXT")):
        if nome not in cols:
            con.execute(f"ALTER TABLE chamados ADD COLUMN {nome} {tipo}")
    con.execute("CREATE TABLE IF NOT EXISTS sessoes(tel TEXT PRIMARY KEY, payload TEXT, atualizado TEXT)")
    con.execute("CREATE INDEX IF NOT EXISTS ix_ch_origem ON chamados(origem)")
    con.commit()
    con.close()


init_db()
POR_ID = {s["id"]: s for s in SUBTIPOS}

# ---------------------------------------------------------------- utilidades
_PII = [(re.compile(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b"), "[CPF]"),
        (re.compile(r"\(?\b\d{2}\)?\s?9?\d{4}[-\s]?\d{4}\b"), "[TEL]"),
        (re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"), "[EMAIL]")]


def mascarar_pii(t: str) -> str:
    for rx, rep in _PII:
        t = rx.sub(rep, t or "")
    return t


def hash_tel(tel: str) -> str:
    return hashlib.sha256((SALT + tel).encode()).hexdigest()[:16]


_END_RX = re.compile(r"\b((?:rua|r\.|av\.?|avenida|estrada|travessa|tv\.|largo|praça|praca|alameda|beco)\s+(?!(?:em|no|na|aqui|perto|que|ja|já|e|mais|muito|com|sem|depois|ao|onde)\b)[^,.\n]{2,50}?(?:,?\s*(?:n[ºo°.]?\s*)?\d{1,5})?)(?=[,.\n]|$|\s+(?:em|no|na)\s|\s+bairro)", re.I)


def extrair_endereco(texto: str):
    m = _END_RX.search(texto or "")
    return m.group(1).strip() if m else None


def _dist_m(lat1, lon1, lat2, lon2):
    return hypot((lon1 - lon2) * cos(radians(lat1)) * 111320, (lat1 - lat2) * 110570)


def protocolo_novo(con):
    n = con.execute("SELECT COUNT(*) FROM chamados WHERE origem='whatsapp'").fetchone()[0] + 1
    return f"MVP-{datetime.now():%Y%m%d}-{n:06d}"


def localizar(texto, lat, lon, endereco_llm=None, bairro_llm=None):
    """Retorna dict(bairro, ap, regiao, lat, lon, logradouro, precisao) ou None."""
    if lat is not None and lon is not None:
        if not dentro_do_rio(lat, lon):
            return {"fora": True}
        b, km = bairro_mais_proximo(lat, lon)
        return dict(bairro=b[0], ap=b[1], regiao=b[2], lat=lat, lon=lon, precisao="gps",
                    logradouro=extrair_endereco(texto) or endereco_llm)
    b = achar_bairro_texto(" ".join(filter(None, [texto, bairro_llm])))
    if b:
        return dict(bairro=b[0], ap=b[1], regiao=b[2], lat=b[3], lon=b[4], precisao="bairro",
                    logradouro=extrair_endereco(texto) or endereco_llm)
    return None


def buscar_duplicado(con, sid, loc):
    desde = (datetime.now() - timedelta(days=7)).date().isoformat()
    q = con.execute("""SELECT protocolo, lat, lon, logradouro, bairro FROM chamados
        WHERE subtipo_id=? AND data_abertura>=? AND bairro=?
          AND status IN ('Aberto','Em andamento','Pendente') ORDER BY data_abertura DESC LIMIT 300""",
                    (sid, desde, loc["bairro"])).fetchall()
    for r in q:
        if loc["precisao"] == "gps" and r["lat"] is not None and _dist_m(loc["lat"], loc["lon"], r["lat"], r["lon"]) <= 60:
            return r["protocolo"]
        if loc.get("logradouro") and r["logradouro"] and loc["logradouro"].lower() in r["logradouro"].lower():
            return r["protocolo"]
    return None


# ---------------------------------------------------------------- núcleo conversacional
def _sessao_get(con, tel):
    r = con.execute("SELECT payload FROM sessoes WHERE tel=?", (tel,)).fetchone()
    return json.loads(r["payload"]) if r else None


def _sessao_set(con, tel, payload):
    if payload is None:
        con.execute("DELETE FROM sessoes WHERE tel=?", (tel,))
    else:
        con.execute("INSERT OR REPLACE INTO sessoes VALUES(?,?,?)", (tel, json.dumps(payload), datetime.now().isoformat()))


def _texto_orgao(sigla):
    n, ext, contato = ORGAOS[sigla][0], ORGAOS[sigla][1], ORGAOS[sigla][2]
    return f"{n} ({contato})" if ext and contato else n


def _prazo_txt(s):
    p = s["prazo_dias"]
    if s["externo"] or p == 0:
        return None
    return "até 24 horas" if p <= 1 else f"até {p} dias"


def registrar(con, tel_h, s, loc, descricao, resumo, conf, tem_foto):
    agora = datetime.now()
    prot = protocolo_novo(con)
    dup = buscar_duplicado(con, s["id"], loc) if not s["externo"] else None
    status = "Encaminhado (externo)" if s["externo"] else "Aberto"
    con.execute("""INSERT INTO chamados(protocolo,data_abertura,hora,canal,categoria,tipo,subtipo_id,subtipo,orgao,bairro,ap,regiao,
        logradouro,lat,lon,descricao,status,data_encerramento,prazo_dias,urgencia,no_prazo,origem,confianca,resposta_cidadao,
        telefone_hash,tem_foto,duplicado_de,precisao,resumo) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (prot, agora.date().isoformat(), agora.hour, "WhatsApp", s["categoria"], s["tipo"], s["id"], s["subtipo"], s["orgao"],
                 loc["bairro"], loc["ap"], loc["regiao"], loc.get("logradouro"), loc["lat"], loc["lon"],
                 mascarar_pii(descricao)[:1000], status, None, s["prazo_dias"], s["urgencia"], 1, "whatsapp", conf, None,
                 tel_h, int(tem_foto), dup, loc["precisao"], mascarar_pii(resumo or "")[:300]))
    return prot, dup


def montar_resposta(s, prot, loc, dup, emerg):
    linhas = []
    if emerg:
        linhas.append(f"🚨 {emerg['instrucao']}")
    if s["externo"]:
        linhas.append(f"Este assunto não é atendido pela Prefeitura, mas registramos o relato (protocolo {prot}) para acompanhamento.")
        linhas.append(f"👉 Acione: {_texto_orgao(s['orgao'])}.")
    else:
        linhas.append(f"✅ Chamado registrado! Protocolo *{prot}*")
        linhas.append(f"📌 {s['subtipo']}")
        linhas.append(f"📍 {loc.get('logradouro') + ', ' if loc.get('logradouro') else ''}{loc['bairro']}"
                      + (" (localização aproximada pelo bairro — se quiser, envie a rua/número ou o pin 📍 para refinar)" if loc["precisao"] == "bairro" else ""))
        linhas.append(f"🏛️ Órgão responsável: {_texto_orgao(s['orgao'])}")
        if _prazo_txt(s):
            linhas.append(f"⏱️ Prazo estimado: {_prazo_txt(s)}")
        if dup:
            linhas.append(f"ℹ️ Já havia um chamado aberto no mesmo local (protocolo {dup}); seu relato foi somado a ele.")
        linhas.append("Você pode acompanhar pelo 1746 informando o protocolo.")
    return "\n".join(linhas)


def processar_mensagem(telefone: str, texto: str = "", imagem: bytes | None = None, mime: str = "image/jpeg",
                       lat: float | None = None, lon: float | None = None, forcar_offline: bool = False) -> dict:
    """Uma mensagem do cidadão -> resposta + (opcional) chamado registrado."""
    texto = (texto or "").strip()
    tel = hash_tel(telefone)
    with _lock:
        con = db()
        try:
            sess = _sessao_get(con, tel)
            # 0) Refinamento do último chamado (endereço/pin enviado logo depois do registro)
            if sess and sess.get("etapa") == "refinar":
                end = extrair_endereco(texto)
                if (lat is not None or end) and len(texto.split()) <= 10:
                    loc = localizar(texto, lat, lon) or {}
                    if loc.get("fora"):
                        return {"resposta": "Essa localização parece fora do Rio. Envie o endereço ou o pin correto.", "protocolo": None, "etapa": "refinar"}
                    if lat is not None and loc:
                        con.execute("UPDATE chamados SET lat=?,lon=?,precisao='gps',bairro=?,ap=?,regiao=? WHERE protocolo=?",
                                    (lat, lon, loc["bairro"], loc["ap"], loc["regiao"], sess["protocolo"]))
                    if end:
                        con.execute("UPDATE chamados SET logradouro=? WHERE protocolo=?", (end, sess["protocolo"]))
                    _sessao_set(con, tel, None); con.commit()
                    return {"resposta": f"📍 Localização atualizada no protocolo *{sess['protocolo']}*. Obrigado!",
                            "protocolo": sess["protocolo"], "etapa": "refinado"}
                _sessao_set(con, tel, None); sess = None
            # 1) Escolha numerada após pergunta de esclarecimento
            if sess and sess.get("etapa") == "escolher" and texto in {"1", "2", "3"} and int(texto) <= len(sess["opcoes"]):
                sess = {**sess, "subtipo_id": sess["opcoes"][int(texto) - 1], "etapa": "localizar"}
                texto_extra = ""
            # 2) Aguardando localização
            elif sess and sess.get("etapa") == "localizar":
                texto_extra = texto
            else:
                sess = None
                texto_extra = ""

            if sess is None:
                r = agente.triar(texto, imagem, mime, forcar_offline)
                emerg = r["emergencia"]
                s = r["subtipo"]
                if s is None or r["precisa_esclarecer"]:
                    cands = [c for c in (r.get("candidatos") or []) if c in POR_ID][:3]
                    if cands and not emerg:
                        _sessao_set(con, tel, {"etapa": "escolher", "opcoes": cands, "texto": texto, "tem_foto": bool(imagem),
                                               "lat": lat, "lon": lon})
                        con.commit()
                        op = "\n".join(f"{i+1}) {POR_ID[c]['subtipo']}" for i, c in enumerate(cands))
                        return {"resposta": f"Quase lá! Qual destes descreve melhor o problema?\n{op}\n(responda com o número ou descreva melhor)",
                                "protocolo": None, "etapa": "escolher"}
                    msg = "Não consegui identificar o problema. Pode descrever com mais detalhes (o que é e onde fica) e, se puder, mandar uma foto?"
                    if emerg:
                        msg = f"🚨 {emerg['instrucao']}\n\n" + msg
                    return {"resposta": msg, "protocolo": None, "etapa": "inicio", "emergencia": emerg}
                payload = {"etapa": "localizar", "subtipo_id": s["id"], "texto": texto, "tem_foto": bool(imagem),
                           "resumo": r.get("resumo"), "conf": r.get("confianca"), "emerg": emerg,
                           "lat": lat, "lon": lon, "end_llm": r.get("endereco"), "bairro_llm": r.get("bairro")}
            else:
                payload = {**sess, "texto": (sess.get("texto", "") + " " + texto_extra).strip()}
                if lat is not None:
                    payload["lat"], payload["lon"] = lat, lon
                s = POR_ID[payload["subtipo_id"]]
                emerg = payload.get("emerg")

            # localização: pin > texto atual > texto acumulado
            la, lo = payload.get("lat"), payload.get("lon")
            loc = localizar(payload["texto"], la, lo, payload.get("end_llm"), payload.get("bairro_llm"))
            if loc and loc.get("fora"):
                _sessao_set(con, tel, payload); con.commit()
                return {"resposta": "A localização enviada parece estar fora do município do Rio de Janeiro. Pode enviar o endereço ou o pin correto?",
                        "protocolo": None, "etapa": "localizar"}
            if loc is None:
                _sessao_set(con, tel, payload); con.commit()
                return {"resposta": ("🚨 " + emerg["instrucao"] + "\n\n" if emerg else "") +
                        f"Entendi: *{s['subtipo']}*. Para registrar, me diga *onde* é: envie sua 📍 localização (clipe > Localização) "
                        "ou escreva rua, número e bairro.", "protocolo": None, "etapa": "localizar", "emergencia": emerg}

            prot, dup = registrar(con, tel, s, loc, payload["texto"], payload.get("resumo"), payload.get("conf"), payload.get("tem_foto"))
            _sessao_set(con, tel, {"etapa": "refinar", "protocolo": prot} if (not s["externo"] and (loc["precisao"] == "bairro" or not loc.get("logradouro"))) else None)
            con.commit()
            resp = montar_resposta(s, prot, loc, dup, emerg)
            return {"resposta": resp, "protocolo": prot, "etapa": "registrado", "subtipo": s["subtipo"], "orgao": s["orgao"],
                    "bairro": loc["bairro"], "duplicado_de": dup, "emergencia": emerg}
        finally:
            con.close()


# ---------------------------------------------------------------- WhatsApp Cloud API
def enviar_whatsapp(para: str, texto: str):
    tok, pid = os.getenv("WHATSAPP_TOKEN"), os.getenv("WHATSAPP_PHONE_ID")
    if not (tok and pid):
        OUTBOX.append({"para_hash": hash_tel(para), "texto": texto})
        return
    import httpx
    httpx.post(f"https://graph.facebook.com/v21.0/{pid}/messages", headers={"Authorization": f"Bearer {tok}"},
               json={"messaging_product": "whatsapp", "to": para, "type": "text", "text": {"body": texto}}, timeout=15)


def baixar_midia(media_id: str):
    import httpx
    tok = os.getenv("WHATSAPP_TOKEN")
    h = {"Authorization": f"Bearer {tok}"}
    meta = httpx.get(f"https://graph.facebook.com/v21.0/{media_id}", headers=h, timeout=15).json()
    r = httpx.get(meta["url"], headers=h, timeout=30)
    return r.content, meta.get("mime_type", "image/jpeg")


@app.get("/webhook")
def verificar(request: Request):
    q = request.query_params
    if q.get("hub.mode") == "subscribe" and q.get("hub.verify_token") == os.getenv("WHATSAPP_VERIFY_TOKEN", "dev-token"):
        return Response(q.get("hub.challenge", ""), media_type="text/plain")
    raise HTTPException(403)


@app.post("/webhook")
async def receber(request: Request):
    corpo = await request.body()
    segredo = os.getenv("WHATSAPP_APP_SECRET")
    if segredo:  # valida assinatura da Meta
        esperado = "sha256=" + hmac.new(segredo.encode(), corpo, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(esperado, request.headers.get("X-Hub-Signature-256", "")):
            raise HTTPException(403, "assinatura inválida")
    dados = json.loads(corpo or b"{}")
    for entry in dados.get("entry", []):
        for ch in entry.get("changes", []):
            for m in ch.get("value", {}).get("messages", []):
                tel, tipo = m["from"], m.get("type")
                texto, img, mime, lat, lon = "", None, "image/jpeg", None, None
                if tipo == "text":
                    texto = m["text"]["body"]
                elif tipo == "image":
                    texto = m["image"].get("caption", "")
                    try:
                        img, mime = baixar_midia(m["image"]["id"])
                    except Exception:
                        img = None
                elif tipo == "location":
                    lat, lon = m["location"]["latitude"], m["location"]["longitude"]
                else:
                    enviar_whatsapp(tel, "Por enquanto só entendo texto, foto e localização 🙂")
                    continue
                r = processar_mensagem(tel, texto, img, mime, lat, lon)
                enviar_whatsapp(tel, r["resposta"])
    return {"ok": True}


# ---------------------------------------------------------------- API do painel / simulador
class Sim(BaseModel):
    telefone: str = "5521999990000"
    texto: str = ""
    lat: float | None = None
    lon: float | None = None
    imagem_base64: str | None = None
    mime: str = "image/jpeg"
    offline: bool = False


@app.post("/api/simular")
def simular(m: Sim):
    img = base64.b64decode(m.imagem_base64) if m.imagem_base64 else None
    return processar_mensagem(m.telefone, m.texto, img, m.mime, m.lat, m.lon, m.offline)


def _filtros(ap=None, categoria=None, orgao=None, dias=None, origem=None, subtipo_id=None):
    w, a = ["1=1"], []
    if ap: w.append("ap=?"); a.append(ap)
    if categoria: w.append("categoria=?"); a.append(categoria)
    if orgao: w.append("orgao=?"); a.append(orgao)
    if origem: w.append("origem=?"); a.append(origem)
    if subtipo_id: w.append("subtipo_id=?"); a.append(subtipo_id)
    if dias: w.append("data_abertura>=?"); a.append((datetime(2026, 11, 28) - timedelta(days=int(dias))).date().isoformat())
    return " AND ".join(w), a


@app.get("/api/resumo")
def resumo(ap: int | None = None, categoria: str | None = None, orgao: str | None = None, dias: int | None = None, origem: str | None = None):
    where, a = _filtros(ap, categoria, orgao, dias, origem)
    con = db()
    q = lambda sql, *x: [dict(r) for r in con.execute(sql, [*a, *x])]
    out = {
        "total": con.execute(f"SELECT COUNT(*) FROM chamados WHERE {where}", a).fetchone()[0],
        "por_categoria": q(f"SELECT categoria k, COUNT(*) n FROM chamados WHERE {where} GROUP BY 1 ORDER BY n DESC"),
        "top_subtipos": q(f"SELECT subtipo k, COUNT(*) n FROM chamados WHERE {where} GROUP BY 1 ORDER BY n DESC LIMIT 12"),
        "por_orgao": q(f"""SELECT orgao k, COUNT(*) n, ROUND(100.0*AVG(no_prazo),1) pct_no_prazo FROM chamados
                           WHERE {where} AND status!='Encaminhado (externo)' GROUP BY 1 ORDER BY n DESC LIMIT 15"""),
        "por_bairro": q(f"SELECT bairro k, COUNT(*) n FROM chamados WHERE {where} GROUP BY 1 ORDER BY n DESC LIMIT 15"),
        "por_ap": q(f"SELECT ap k, COUNT(*) n FROM chamados WHERE {where} GROUP BY 1 ORDER BY 1"),
        "por_canal": q(f"SELECT canal k, COUNT(*) n FROM chamados WHERE {where} GROUP BY 1 ORDER BY n DESC"),
        "por_status": q(f"SELECT status k, COUNT(*) n FROM chamados WHERE {where} GROUP BY 1 ORDER BY n DESC"),
        "por_mes": q(f"SELECT substr(data_abertura,1,7) k, COUNT(*) n FROM chamados WHERE {where} GROUP BY 1 ORDER BY 1"),
        "ao_vivo": con.execute("SELECT COUNT(*) FROM chamados WHERE origem='whatsapp'").fetchone()[0],
    }
    con.close()
    return out


@app.get("/api/mapa")
def mapa(ap: int | None = None, categoria: str | None = None, orgao: str | None = None, dias: int | None = 90,
         origem: str | None = None, subtipo_id: int | None = None, limite: int = 4000):
    where, a = _filtros(ap, categoria, orgao, dias, origem, subtipo_id)
    con = db()
    rows = con.execute(f"""SELECT lat,lon,subtipo,bairro,orgao,protocolo,urgencia FROM chamados WHERE {where}
                           AND lat IS NOT NULL ORDER BY RANDOM() LIMIT ?""", [*a, min(limite, 10000)]).fetchall()
    con.close()
    return [list(map(lambda v: v, tuple(r))) for r in rows]


@app.get("/api/chamados")
def chamados(origem: str | None = "whatsapp", limite: int = 30):
    con = db()
    rows = con.execute("""SELECT protocolo,data_abertura,hora,subtipo,orgao,bairro,logradouro,status,urgencia,duplicado_de,precisao,resumo,descricao
                          FROM chamados WHERE origem=? ORDER BY rowid DESC LIMIT ?""", (origem, min(limite, 200))).fetchall()
    con.close()
    return [dict(r) for r in rows]


@app.get("/api/catalogo")
def catalogo():
    return [{k: s[k] for k in ("id", "categoria", "tipo", "subtipo", "orgao", "prazo_dias", "urgencia", "externo")} for s in SUBTIPOS]


@app.get("/api/saude")
def saude():
    return {"ok": True, "llm": bool(os.getenv("ANTHROPIC_API_KEY")), "modelo": agente.MODELO, "whatsapp_real": bool(os.getenv("WHATSAPP_TOKEN"))}


app.mount("/static", StaticFiles(directory=os.path.join(os.path.dirname(__file__), "static")), name="static")


@app.get("/")
def painel():
    return FileResponse(os.path.join(os.path.dirname(__file__), "static", "painel.html"))
