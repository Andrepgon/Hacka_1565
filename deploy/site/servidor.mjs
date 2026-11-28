// Segunda hospedagem do site (Railway). Serve os MESMOS arquivos que o Vercel publica
// (V1_Site/site), sem copiar regra nenhuma:
//   - os repasses e atalhos vêm do vercel.json;
//   - /api/<nome> executa a mesma função de api/<nome>.js que roda no Vercel;
//   - o resto são arquivos estáticos.
// Só usa a biblioteca padrão do Node 22. Variáveis: PORT, SITE_DIR, OPENAI_API_KEY, MAPTILER_API_KEY.
import { createServer } from 'node:http';
import { createReadStream, existsSync, readFileSync, statSync } from 'node:fs';
import { createRequire } from 'node:module';
import { extname, join, resolve, sep } from 'node:path';
import { fileURLToPath } from 'node:url';

const AQUI = fileURLToPath(new URL('.', import.meta.url));
const SITE = resolve(process.env.SITE_DIR || join(AQUI, '..', '..', 'V1_Site', 'site'));
const PORTA = Number(process.env.PORT || 8080);
const LIMITE_CORPO = 8 * 1024 * 1024; // o mesmo limite da função de chat no Vercel
const require = createRequire(import.meta.url);

// A função de observação monta o endereço do próprio site com esta variável do Vercel.
if (!process.env.VERCEL_PROJECT_PRODUCTION_URL && process.env.RAILWAY_PUBLIC_DOMAIN) {
  process.env.VERCEL_PROJECT_PRODUCTION_URL = process.env.RAILWAY_PUBLIC_DOMAIN;
}

const TIPOS = {
  '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.json': 'application/json; charset=utf-8',
  '.css': 'text/css; charset=utf-8', '.svg': 'image/svg+xml', '.png': 'image/png', '.jpg': 'image/jpeg',
  '.jpeg': 'image/jpeg', '.webp': 'image/webp', '.gif': 'image/gif', '.ico': 'image/x-icon',
  '.mp4': 'video/mp4', '.webm': 'video/webm', '.woff2': 'font/woff2', '.geojson': 'application/geo+json',
};
// O que o .vercelignore deixa de fora também não é servido aqui.
const PROIBIDO = /(^|\/)\.|\.(py|mjs|md)$|(^|\/)(template\.html|logo\.b64|land_dots\.json|config\.local\.js|abertura\.job\.json|abertura\.err\.txt|vercel\.json)$|^\/api\//i;

const { rewrites = [] } = JSON.parse(readFileSync(join(SITE, 'vercel.json'), 'utf8'));
const regras = rewrites.map(({ source, destination }) => {
  const nomes = [];
  const padrao = source.replace(/:(\w+)(\*)?/g, (_, nome, resto) => {
    nomes.push(nome);
    return resto ? '(.*)' : '([^/]+)';
  });
  return { re: new RegExp(`^${padrao}$`), nomes, destination };
});

function reescrever(caminho) {
  for (const { re, nomes, destination } of regras) {
    const m = re.exec(caminho);
    if (m) return nomes.reduce((d, nome, i) => d.replace(new RegExp(`:${nome}\\*?`), m[i + 1]), destination);
  }
  return null;
}

function lerCorpo(req) {
  return new Promise((ok, erro) => {
    const partes = [];
    let total = 0;
    req.on('data', (p) => {
      total += p.length;
      if (total > LIMITE_CORPO) { erro(Object.assign(new Error('corpo grande demais'), { status: 413 })); req.destroy(); }
      else partes.push(p);
    });
    req.on('end', () => ok(Buffer.concat(partes)));
    req.on('error', erro);
  });
}

const FORA_DO_REPASSE = new Set(['host', 'connection', 'content-length', 'accept-encoding', 'transfer-encoding', 'keep-alive', 'upgrade']);

async function repassar(req, res, destino, consulta) {
  const headers = {};
  for (const [k, v] of Object.entries(req.headers)) if (!FORA_DO_REPASSE.has(k)) headers[k] = v;
  const temCorpo = !['GET', 'HEAD'].includes(req.method);
  const r = await fetch(destino + consulta, {
    method: req.method, headers, redirect: 'manual',
    body: temCorpo ? await lerCorpo(req) : undefined,
    signal: AbortSignal.timeout(120_000),
  });
  const saida = {};
  for (const [k, v] of r.headers) {
    if (!['content-encoding', 'content-length', 'transfer-encoding', 'connection', 'set-cookie'].includes(k)) saida[k] = v;
  }
  const cookies = r.headers.getSetCookie(); // cada visitante tem a sua demonstração: o cookie precisa voltar
  if (cookies.length) saida['set-cookie'] = cookies;
  res.writeHead(r.status, saida);
  res.end(Buffer.from(await r.arrayBuffer()));
}

async function executarFuncao(req, res, arquivo, url) {
  req.query = Object.fromEntries(url.searchParams);
  if (!['GET', 'HEAD'].includes(req.method)) {
    const texto = (await lerCorpo(req)).toString('utf8');
    try { req.body = JSON.parse(texto || '{}'); } catch { req.body = texto; }
  }
  res.status = (codigo) => { res.statusCode = codigo; return res; };
  res.json = (dados) => {
    res.setHeader('Content-Type', 'application/json; charset=utf-8');
    res.end(JSON.stringify(dados));
    return res;
  };
  await require(arquivo)(req, res);
}

function arquivoDe(caminho) {
  const alvo = resolve(SITE, '.' + caminho);
  if (alvo !== SITE && !alvo.startsWith(SITE + sep)) return null; // nunca sai da pasta do site
  return existsSync(alvo) ? { alvo, info: statSync(alvo) } : null;
}

function enviarArquivo(req, res, { alvo, info }) {
  const headers = {
    'Content-Type': TIPOS[extname(alvo).toLowerCase()] || 'application/octet-stream',
    'Cache-Control': 'public, max-age=0, must-revalidate',
    'Accept-Ranges': 'bytes',
  };
  let inicio = 0;
  let fim = info.size - 1;
  const faixa = /^bytes=(\d*)-(\d*)$/.exec(req.headers.range || ''); // vídeo precisa de faixas
  let codigo = 200;
  if (faixa && (faixa[1] || faixa[2])) {
    if (faixa[1]) { inicio = Number(faixa[1]); if (faixa[2]) fim = Math.min(Number(faixa[2]), fim); }
    else inicio = Math.max(info.size - Number(faixa[2]), 0);
    if (inicio > fim) { res.writeHead(416, { 'Content-Range': `bytes */${info.size}` }); return res.end(); }
    codigo = 206;
    headers['Content-Range'] = `bytes ${inicio}-${fim}/${info.size}`;
  }
  headers['Content-Length'] = fim - inicio + 1;
  res.writeHead(codigo, headers);
  if (req.method === 'HEAD' || info.size === 0) return res.end();
  createReadStream(alvo, { start: inicio, end: fim }).pipe(res);
}

createServer(async (req, res) => {
  try {
    const url = new URL(req.url, 'http://local');
    const caminho = decodeURIComponent(url.pathname);

    if (caminho === '/healthz') { res.writeHead(200, { 'Content-Type': 'text/plain' }); return res.end('ok'); }

    const funcao = /^\/api\/([a-z0-9_-]+)$/i.exec(caminho);
    if (funcao) {
      const arquivo = join(SITE, 'api', `${funcao[1]}.js`);
      if (existsSync(arquivo)) return await executarFuncao(req, res, arquivo, url);
    }

    const destino = reescrever(caminho);
    if (destino?.startsWith('http')) return await repassar(req, res, destino, url.search);
    const interno = destino || caminho;

    if (PROIBIDO.test(interno) || !['GET', 'HEAD'].includes(req.method)) { res.writeHead(404); return res.end(); }
    let achado = arquivoDe(interno);
    if (achado?.info.isDirectory()) {
      if (!interno.endsWith('/')) { res.writeHead(308, { Location: `${url.pathname}/${url.search}` }); return res.end(); }
      achado = arquivoDe(`${interno}index.html`);
    }
    if (!achado || !achado.info.isFile()) { res.writeHead(404, { 'Content-Type': 'text/plain' }); return res.end('não encontrado'); }
    return enviarArquivo(req, res, achado);
  } catch (e) {
    console.error('erro no pedido', e.name);
    if (!res.headersSent) res.writeHead(e.status || 502);
    res.end();
  }
}).listen(PORTA, '0.0.0.0', () => console.log(`site em :${PORTA} a partir de ${SITE}`));
