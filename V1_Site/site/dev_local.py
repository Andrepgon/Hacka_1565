"""Site completo em http://localhost:3000 para iterar, sem chave de API e sem o agente de LLM.

    1) em um terminal:   cd backend && uv sync && LLM_FAKE=1 uv run uvicorn app.main:app --port 8000
    2) em outro:         cd V1_Site/site && python dev_local.py

Serve o site inteiro e encaminha /api/pos-dado/* e /api/pre-dado/* para o backend local (porta 8000),
assim a aba Chamados funciona como em produção, com decisões por regras (LLM_FAKE=1).
Só usa a biblioteca padrão. Variáveis: PORTA (3000), BACKEND (http://localhost:8000).
"""
import mimetypes
import os
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PASTA = os.path.dirname(os.path.abspath(__file__))
PORTA = int(os.getenv("PORTA", "3000"))
BACKEND = os.getenv("BACKEND", "http://localhost:8000").rstrip("/")


class H(BaseHTTPRequestHandler):
    def _enviar(self, codigo, dados, tipo):
        self.send_response(codigo)
        self.send_header("content-type", tipo)
        self.send_header("cache-control", "no-store")
        self.end_headers()
        self.wfile.write(dados)

    def _tratar(self):
        caminho = self.path.split("?")[0]
        if caminho.startswith(("/api/pos-dado", "/api/pre-dado")):
            n = int(self.headers.get("content-length") or 0)
            corpo = self.rfile.read(n) if n else None
            req = urllib.request.Request(BACKEND + self.path, data=corpo, method=self.command,
                                         headers={"content-type": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=120) as r:
                    return self._enviar(r.status, r.read(), "application/json")
            except urllib.error.HTTPError as e:
                return self._enviar(e.code, e.read(), "application/json")
            except OSError:
                return self._enviar(502, b'{"detail":"Backend local fora do ar. Suba o uvicorn na porta 8000."}', "application/json")
        arq = os.path.normpath(os.path.join(PASTA, "olho_na_pista.html" if caminho == "/" else caminho.lstrip("/")))
        if os.path.isdir(arq):
            arq = os.path.join(arq, "index.html")
        if not arq.startswith(PASTA) or not os.path.isfile(arq):
            return self._enviar(404, b"nao encontrado", "text/plain")
        with open(arq, "rb") as f:
            self._enviar(200, f.read(), mimetypes.guess_type(arq)[0] or "application/octet-stream")

    do_GET = do_POST = _tratar

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    print(f"Site em http://localhost:{PORTA}  (backend em {BACKEND})")
    ThreadingHTTPServer(("127.0.0.1", PORTA), H).serve_forever()
