#!/usr/bin/env python3
"""Check hackathon credentials with cheap real calls, never printing secret values.

Usage:
  python scripts/check-env.py                 # ~/.hackathon/.env.hackathon, else ./.env
  python scripts/check-env.py path/to/.env
  python scripts/check-env.py --offline       # only checks which variables are set

Stdlib only. Uses httpx if installed, otherwise urllib. Postgres check needs psycopg.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

try:
    import httpx  # optional
except ImportError:
    httpx = None

OK, FAIL, SKIP, WARN = "✅", "❌", "⏭", "⚠️"
TIMEOUT = 10
RIO_ADDRESS = "Praça Floriano, Centro, Rio de Janeiro"
RIO_BBOX = (-23.1, -22.7, -43.8, -43.1)  # lat_min, lat_max, lon_min, lon_max

KNOWN_VARS = {
    "OPENAI_API_KEY", "MODEL_ROUTER", "MODEL_ANSWER", "MODEL_EMBEDDINGS", "DATABASE_URL",
    "SUPABASE_URL", "SUPABASE_ANON_KEY", "SUPABASE_SERVICE_ROLE_KEY", "MAPTILER_API_KEY",
    "VITE_MAPTILER_API_KEY", "TELEGRAM_BOT_TOKEN", "BACKEND_URL", "TURN_BUDGET_USD", "LLM_FAKE",
    "APP_SCOPE", "WHATSAPP_TOKEN", "WHATSAPP_PHONE_NUMBER_ID", "WHATSAPP_VERIFY_TOKEN",
    "WHATSAPP_APP_SECRET", "WHATSAPP_GRAPH_VERSION",
    "SUPABASE_PUBLISHABLE_KEY", "SUPABASE_SECRET_KEY", "SUPABASE_DB_PASSWORD", "SUPABASE_PROJECT_REF",
} | {  # optional backend knobs (CONTRATO.md, "Variáveis opcionais"); all have defaults
    "SQLITE_PATH", "MODEL_WEB_SEARCH", "AGENT_MAX_ROUNDS", "TOOL_TIMEOUT_S", "HISTORY_MAX_TOKENS",
    "ESTIMATE_OUTPUT_TOKENS", "LLM_TIMEOUT_S", "FRONT_DIST", "RAG_INDEX_DIR", "RAG_CACHE_PATH",
    "RAG_CHUNK_CHARS", "RAG_OVERLAP_CHARS", "RAG_MIN_SIMILARITY", "RAG_POOL",
}
# newer Supabase key names -> names used by the contract
ALIASES = {"SUPABASE_PUBLISHABLE_KEY": "SUPABASE_ANON_KEY", "SUPABASE_SECRET_KEY": "SUPABASE_SERVICE_ROLE_KEY"}
POOLER_HOSTS = ("aws-0-sa-east-1.pooler.supabase.com", "aws-1-sa-east-1.pooler.supabase.com")
SECRET_VALUES: list[str] = []
ROWS: list[tuple[str, str, str]] = []


# ---------- env loading ----------

def parse_env_file(path: Path) -> dict[str, str]:
    """Minimal .env parser: KEY=VALUE, optional 'export', quotes, ' #' comments."""
    out: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].lstrip()
        key, sep, value = line.partition("=")
        if not sep:
            continue
        key, value = key.strip(), value.strip()
        if value[:1] in ("'", '"') and value[-1:] == value[:1] and len(value) >= 2:
            value = value[1:-1]
        else:
            value = re.split(r"\s+#", value, maxsplit=1)[0].strip()
        if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
            out[key] = value
    return out


def pick_env_file(arg: str | None) -> Path | None:
    if arg:
        return Path(arg).expanduser()
    for cand in (Path.home() / ".hackathon" / ".env.hackathon", Path.cwd() / ".env"):
        if cand.is_file():
            return cand
    return None


def redact(text: str) -> str:
    """Remove any loaded secret value from a message before printing."""
    for value in SECRET_VALUES:
        text = text.replace(value, "***")
        quoted = urllib.parse.quote(value, safe="")
        if quoted != value:
            text = text.replace(quoted, "***")
    return re.sub(r"(postgres(?:ql)?://[^:/@\s]+):[^@\s]+@", r"\1:***@", text)


def add(name: str, status: str, reason: str) -> None:
    ROWS.append((name, status, redact(reason)))


# ---------- tiny HTTP client ----------

def http_get(url: str, headers: dict[str, str] | None = None) -> tuple[int, str]:
    """Return (status, body). Network errors become status 0 with a short reason."""
    headers = {"User-Agent": "env-check/1.0", **(headers or {})}
    if httpx is not None:
        try:
            r = httpx.get(url, headers=headers, timeout=TIMEOUT, follow_redirects=True)
            return r.status_code, r.text
        except httpx.HTTPError as exc:
            return 0, type(exc).__name__
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", "replace")
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return 0, type(exc).__name__


def json_or_empty(body: str) -> dict:
    try:
        data = json.loads(body)
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError:
        return {}


# ---------- checks ----------

def model_names(env: dict[str, str]) -> list[str]:
    names = []
    for key, default in (("MODEL_ROUTER", "openai:gpt-5.4-mini"), ("MODEL_ANSWER", "openai:gpt-5.5"),
                         ("MODEL_EMBEDDINGS", "openai:text-embedding-3-small"),
                         ("MODEL_WEB_SEARCH", "")):  # empty = MODEL_ROUTER, already listed
        for item in (env.get(key) or default).split(","):
            provider, _, model = item.strip().partition(":")
            if provider == "openai" and model:
                names.append(model)
    return names


def check_openai(env: dict[str, str]) -> None:
    key = env.get("OPENAI_API_KEY")
    if not key:
        if env.get("LLM_FAKE") == "1":
            add("OpenAI", SKIP, "sem chave, mas LLM_FAKE=1 (modo demo)")
        else:
            add("OpenAI", FAIL, "OPENAI_API_KEY ausente (ou use LLM_FAKE=1 para demo)")
        return
    status, body = http_get("https://api.openai.com/v1/models", {"Authorization": f"Bearer {key}"})
    if status != 200:
        add("OpenAI", FAIL, f"GET /v1/models -> {status or body}")
        return
    available = {m.get("id") for m in json_or_empty(body).get("data", [])}
    missing = [m for m in model_names(env) if m not in available]
    if missing:
        add("OpenAI", WARN, f"chave ok ({len(available)} modelos), mas não achei: {', '.join(missing)}")
    else:
        add("OpenAI", OK, f"chave ok, {len(available)} modelos, os configurados existem")


def check_supabase(env: dict[str, str]) -> None:
    url, anon = env.get("SUPABASE_URL", "").rstrip("/"), env.get("SUPABASE_ANON_KEY")
    if not url:
        add("Supabase", SKIP, "SUPABASE_URL ausente")
        return
    if not anon:
        add("Supabase", FAIL, "SUPABASE_URL definida, mas SUPABASE_ANON_KEY ausente")
        return
    status, body = http_get(f"{url}/auth/v1/health", {"apikey": anon})
    if status == 200:
        add("Supabase", OK, "auth/v1/health ok com a anon key")
    elif status in (401, 403):
        add("Supabase", FAIL, f"anon key recusada ({status})")
    else:
        add("Supabase", FAIL, f"auth/v1/health -> {status or body}")
    service = env.get("SUPABASE_SERVICE_ROLE_KEY")
    if service:
        headers = {"apikey": service}
        if service.startswith("eyJ"):  # legacy JWT keys also go as Bearer; sb_secret_ keys do not
            headers["Authorization"] = f"Bearer {service}"
        status, _ = http_get(f"{url}/rest/v1/", headers)
        add("Supabase service role", OK if status == 200 else FAIL, f"rest/v1 -> {status}")


def describe_db_url(db_url: str) -> str:
    try:
        parts = urllib.parse.urlsplit(db_url)
        host, port = parts.hostname or "", parts.port
    except ValueError:
        return "DATABASE_URL malformada"
    if host.endswith("pooler.supabase.com"):
        mode = {5432: "session pooler", 6543: "transaction pooler (desligue prepared statements)"}
        return f"Supabase {mode.get(port, f'pooler porta {port}')}"
    if host.startswith("db.") and host.endswith(".supabase.co"):
        return "host direto do Supabase (só IPv6; prefira o pooler)"
    if host in ("localhost", "127.0.0.1", "db"):
        return "Postgres local"
    return "Postgres"


def check_postgres(env: dict[str, str], offline: bool) -> None:
    db_url = env.get("DATABASE_URL")
    if not db_url:
        if not offline and env.get("SUPABASE_DB_PASSWORD") and supabase_ref(env):
            try_derived_pooler(env)
        else:
            add("Postgres", SKIP, "DATABASE_URL ausente (o app usa memória)")
        return
    kind = describe_db_url(db_url)
    if offline:
        add("Postgres", OK, f"definida: {kind}")
        return
    try:
        import psycopg  # type: ignore
    except ImportError:
        add("Postgres", SKIP, f"{kind}; instale psycopg para testar (uv run --with 'psycopg[binary]')")
        return
    try:
        with psycopg.connect(db_url, connect_timeout=TIMEOUT, prepare_threshold=None) as conn:
            conn.execute("select 1")
            row = conn.execute("select extversion from pg_extension where extname = 'vector'").fetchone()
            if row:
                add("Postgres", OK, f"{kind}; select 1 ok; pgvector {row[0]}")
                return
            avail = conn.execute("select 1 from pg_available_extensions where name = 'vector'").fetchone()
            hint = "rode: create extension vector;" if avail else "pgvector não disponível neste servidor"
            add("Postgres", WARN, f"{kind}; conecta, mas sem pgvector ({hint})")
    except Exception as exc:  # psycopg raises many types; keep the first line only
        add("Postgres", FAIL, f"{kind}; {type(exc).__name__}: {str(exc).splitlines()[0][:120]}")


def supabase_ref(env: dict[str, str]) -> str | None:
    if env.get("SUPABASE_PROJECT_REF"):
        return env["SUPABASE_PROJECT_REF"].strip()
    m = re.match(r"https://([a-z0-9]+)\.supabase\.co", env.get("SUPABASE_URL", "").strip())
    return m.group(1) if m else None


def try_derived_pooler(env: dict[str, str]) -> None:
    """No DATABASE_URL, but ref + DB password exist: try the usual session pooler hosts."""
    try:
        import psycopg  # type: ignore
    except ImportError:
        add("Postgres", SKIP, "DATABASE_URL ausente; instale psycopg para testar o pooler derivado")
        return
    ref, pw = supabase_ref(env), urllib.parse.quote(env["SUPABASE_DB_PASSWORD"], safe="")
    for host in POOLER_HOSTS:
        url = f"postgresql://postgres.{ref}:{pw}@{host}:5432/postgres"
        try:
            with psycopg.connect(url, connect_timeout=TIMEOUT, prepare_threshold=None) as conn:
                row = conn.execute("select extversion from pg_extension where extname = 'vector'").fetchone()
        except Exception:
            continue
        vec = f"pgvector {row[0]}" if row else "sem pgvector (create extension vector;)"
        add("Postgres", WARN, f"DATABASE_URL ausente, mas o pooler {host} conecta ({vec}); "
            "monte a DATABASE_URL com esse host")
        return
    add("Postgres", FAIL, "DATABASE_URL ausente e o pooler derivado não conectou; copie a URL do botão Connect")


def check_maptiler(env: dict[str, str]) -> None:
    key = env.get("MAPTILER_API_KEY")
    if not key:
        add("MapTiler", SKIP, "MAPTILER_API_KEY ausente (mapa e geocoding desligados)")
        return
    q = urllib.parse.quote(RIO_ADDRESS)
    status, body = http_get(f"https://api.maptiler.com/geocoding/{q}.json?key={urllib.parse.quote(key)}&limit=1")
    if status != 200:
        add("MapTiler", FAIL, f"geocoding -> {status or body}")
        return
    feats = json_or_empty(body).get("features") or []
    if not feats:
        add("MapTiler", WARN, "chave ok, mas o endereço de teste não retornou resultado")
        return
    lon, lat = (feats[0].get("center") or [0, 0])[:2]
    inside = RIO_BBOX[0] <= lat <= RIO_BBOX[1] and RIO_BBOX[2] <= lon <= RIO_BBOX[3]
    add("MapTiler", OK if inside else WARN,
        f"geocoding ok ({lat:.3f}, {lon:.3f})" + ("" if inside else ", fora do Rio?"))
    if not env.get("VITE_MAPTILER_API_KEY"):
        add("MapTiler (front)", WARN, "VITE_MAPTILER_API_KEY ausente: o mapa do front não carrega")


def check_telegram(env: dict[str, str]) -> None:
    token = env.get("TELEGRAM_BOT_TOKEN")
    if not token:
        add("Telegram", SKIP, "TELEGRAM_BOT_TOKEN ausente")
        return
    status, body = http_get(f"https://api.telegram.org/bot{token}/getMe")
    data = json_or_empty(body)
    if status == 200 and data.get("ok"):
        add("Telegram", OK, f"getMe ok: @{data['result'].get('username')}")
    else:
        add("Telegram", FAIL, f"getMe -> {status or body} {data.get('description', '')}".strip())


def run_cli(args: list[str]) -> tuple[int, str]:
    exe = shutil.which(args[0])
    if not exe:
        return -1, "não instalado"
    try:
        p = subprocess.run([exe, *args[1:]], capture_output=True, text=True, timeout=25,
                           encoding="utf-8", errors="replace")
        return p.returncode, p.stdout + "\x00" + p.stderr  # \x00 separates stdout from stderr
    except (subprocess.TimeoutExpired, OSError) as exc:
        return -2, type(exc).__name__


def check_clis(offline: bool) -> None:
    clis = [
        ("GitHub CLI", ["gh", "auth", "status"], r"account\s+(\S+)|Logged in to \S+ as (\S+)"),
        ("Vercel CLI", ["vercel", "whoami"], None),  # prints the username alone on stdout
        ("Railway CLI", ["railway", "whoami"], r"Logged in as\s+(.+?)\s*$"),
    ]
    for name, cmd, pattern in clis:
        if offline:
            add(name, OK if shutil.which(cmd[0]) else FAIL,
                "instalado (login não verificado: --offline)" if shutil.which(cmd[0]) else "não instalado")
            continue
        code, out = run_cli(cmd)
        if code == -1:
            add(name, FAIL, "não instalado")
        elif code == 0:
            if pattern is None:
                lines = [ln.strip() for ln in out.split("\x00")[0].splitlines() if ln.strip()]
                who = lines[-1].lstrip("> ") if lines else None
            else:
                who = next((g for m in re.finditer(pattern, out.replace("\x00", "\n"), re.M)
                            for g in m.groups() if g), None)
            add(name, OK, f"logado como {who}" if who else "logado")
        else:
            add(name, FAIL, "não logado (rode o login da CLI)" if code > 0 else f"falhou ({out})")


def check_presence(env: dict[str, str]) -> None:
    groups = [
        ("OpenAI", ["OPENAI_API_KEY"]),
        ("Supabase", ["SUPABASE_URL", "SUPABASE_ANON_KEY", "SUPABASE_SERVICE_ROLE_KEY"]),
        ("Postgres", ["DATABASE_URL"]),
        ("MapTiler", ["MAPTILER_API_KEY", "VITE_MAPTILER_API_KEY"]),
        ("Telegram", ["TELEGRAM_BOT_TOKEN"]),
    ]
    for name, keys in groups:
        have = [k for k in keys if env.get(k)]
        if name == "Postgres" and have:
            add(name, OK, f"definida: {describe_db_url(env['DATABASE_URL'])}")
        elif len(have) == len(keys):
            add(name, OK, "definida" + ("s" if len(keys) > 1 else ""))
        elif have:
            add(name, WARN, "faltam: " + ", ".join(k for k in keys if k not in have))
        elif name == "OpenAI" and env.get("LLM_FAKE") == "1":
            add(name, SKIP, "ausente, mas LLM_FAKE=1")
        else:
            add(name, FAIL if name == "OpenAI" else SKIP, "ausente")


def pooler_hint(env: dict[str, str]) -> str | None:
    if env.get("DATABASE_URL") or not env.get("SUPABASE_URL"):
        return None
    ref_note = "<ref> = subdomínio do SUPABASE_URL" + (
        " (ou SUPABASE_PROJECT_REF)" if env.get("SUPABASE_PROJECT_REF") else "")
    if env.get("SUPABASE_DB_PASSWORD"):
        ref_note += "; <senha> = SUPABASE_DB_PASSWORD, codificada em URL"
    return (
        "DATABASE_URL ausente. Formato do pooler do Supabase:\n"
        "  postgresql://postgres.<ref>:<senha>@aws-0-sa-east-1.pooler.supabase.com:5432/postgres\n"
        f"  {ref_note}. A senha é a do banco, não a anon key.\n"
        "  Confirme host e região no painel do Supabase: botão Connect > connection string (session pooler)."
    )


# ---------- output ----------

def print_table() -> None:
    width = max(len(r[0]) for r in ROWS) if ROWS else 10
    print(f"\n  {'serviço'.ljust(width)}  ok  detalhe")
    print("  " + "-" * (width + 50))
    for name, status, reason in ROWS:
        print(f"  {name.ljust(width)}  {status}  {reason}")
    print()


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # emoji on Windows consoles
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(description="Confere as credenciais do hackathon sem imprimir valores.")
    ap.add_argument("env_file", nargs="?", help="caminho do .env (padrão: ~/.hackathon/.env.hackathon ou ./.env)")
    ap.add_argument("--offline", action="store_true", help="só confere presença, sem rede")
    args = ap.parse_args()

    path = pick_env_file(args.env_file)
    env = dict(os.environ)
    file_keys: list[str] = []
    if path is not None:
        if not path.is_file():
            print(f"Arquivo não encontrado: {path}")
            return 2
        from_file = parse_env_file(path)
        file_keys = list(from_file)
        env.update(from_file)  # file wins over the shell
        print(f"Lendo variáveis de {path} (valores não são exibidos).")
    else:
        print("Nenhum .env encontrado; usando só as variáveis do shell.")
    for alias, name in ALIASES.items():
        if env.get(alias) and not env.get(name):
            env[name] = env[alias]
            print(f"Usando {alias} como {name}.")
    secret_keys = re.compile(r"KEY|TOKEN|SECRET|PASS|DATABASE_URL")
    secrets = {v for k, v in env.items() if secret_keys.search(k) and len(v) >= 6}
    if env.get("DATABASE_URL"):
        try:
            pw = urllib.parse.urlsplit(env["DATABASE_URL"]).password
            if pw:
                secrets |= {pw, urllib.parse.unquote(pw)}
        except ValueError:
            pass
    SECRET_VALUES.extend(sorted((v for v in secrets if len(v) >= 4), key=len, reverse=True))
    if path is not None:
        unknown = sorted(k for k in file_keys if k not in KNOWN_VARS)
        if unknown:  # names only, never values: helps spot typos like OPENAI_KEY
            print("Variáveis no arquivo fora do contrato (só nomes): " + ", ".join(unknown))

    if args.offline:
        check_presence(env)
        check_clis(offline=True)
    else:
        check_openai(env)
        check_supabase(env)
        check_postgres(env, offline=False)
        check_maptiler(env)
        check_telegram(env)
        check_clis(offline=False)
    print_table()
    if hint := pooler_hint(env):
        print(hint + "\n")

    blocking = [r for r in ROWS if r[1] == FAIL and r[0] == "OpenAI"]
    return 1 if blocking else 0


if __name__ == "__main__":
    sys.exit(main())
