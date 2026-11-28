// Backend falso do chat do template, em Node puro, sem dependências e sem LLM (modelo de linguagem).
// Imita /api/chat em SSE, GET /api/chats/{id} e GET /health. Só para uso local.
// Rodar: `pnpm mock` (porta 8000) e depois `pnpm dev`. Permite montar o front sem o backend de pé.
// É aproximado de propósito (docs/CONTRATO.md, "Vocabulário de reason"): usa ids de passo próprios,
// o motivo `model_error`, que está fora do vocabulário, e não devolve 422 para `action` inválida.
// A referência do contrato é o backend com LLM_FAKE=1.
// Palavras na mensagem escolhem o cenário: "mapa", "pedido", "pergunta", "erro", "fora"; o resto
// vira resposta com fontes.
import { createServer } from 'node:http'
import { randomUUID } from 'node:crypto'

const PORT = Number(process.env.PORT || 8000)
const chats = new Map() // chat_id -> [{role, content, sources?}]
/** Devolve uma promise que resolve depois de `ms` milissegundos. */
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

/**
 * Escolhe o cenário do turno. A ação forçada vale primeiro; depois a primeira palavra-chave achada,
 * nesta ordem: mapa, pedido, pergunta, erro, fora.
 * @param {string} message Texto da mensagem.
 * @param {string | undefined} action `confirm`, `cancel` ou nada.
 * @returns {{kind: string}} O tipo de cenário.
 */
function scenario(message, action) {
  const text = message.toLowerCase()
  if (action === 'confirm') return { kind: 'confirmed' }
  if (action === 'cancel') return { kind: 'cancelled' }
  if (text.includes('mapa')) return { kind: 'map' }
  if (text.includes('pedido')) return { kind: 'proposal' }
  if (text.includes('pergunta')) return { kind: 'question' }
  if (text.includes('erro')) return { kind: 'error' }
  if (text.includes('fora')) return { kind: 'refusal' }
  return { kind: 'answer' }
}

/**
 * Escreve na resposta os eventos de um turno inteiro, de `turn.start` a `done`, e fecha a resposta.
 * Guarda a mensagem do usuário e o texto da resposta no histórico em memória da conversa.
 * Todo turno termina com um `cost` de valor sorteado entre 1800 e 2700 milionésimos de dólar.
 * @param {import('node:http').ServerResponse} res Resposta já aberta como text/event-stream.
 * @param {{chat_id?: string, message?: string, action?: string}} body Corpo do POST /api/chat; sem `chat_id`, cria uma conversa nova.
 */
async function runTurn(res, body) {
  const chatId = body.chat_id || randomUUID()
  const turnId = randomUUID()
  let seq = 0
  /** Escreve um bloco SSE `data:` com o tipo, o próximo `seq`, o id do turno e os campos dados. */
  const send = (type, fields = {}) => res.write(`data: ${JSON.stringify({ type, seq: ++seq, turn_id: turnId, ...fields })}\n\n`)
  /** Envia o passo como `running`, espera `ms` milissegundos e o envia como `done`. */
  const step = async (id, label, ms = 350) => {
    send('step', { id, label, status: 'running' })
    await sleep(ms)
    send('step', { id, label, status: 'done' })
  }
  /** Envia o texto palavra por palavra em eventos `text.delta`, com 25 ms entre eles. */
  const stream = async (text) => {
    for (const piece of text.match(/\S+\s*/g) ?? []) {
      send('text.delta', { text: piece })
      await sleep(25)
    }
  }

  const history = chats.get(chatId) ?? []
  history.push({ role: 'user', content: body.message })
  let answer = ''
  const sources = []

  send('turn.start', { chat_id: chatId })
  await step('route', 'Entendendo o pedido')
  const sc = scenario(body.message ?? '', body.action)

  switch (sc.kind) {
    case 'answer': {
      await step('search', 'Buscando nos documentos', 600)
      sources.push(
        { n: 1, title: 'Guia de serviços (exemplo)', snippet: 'O prazo de atendimento é de até 30 dias corridos.', kind: 'doc' },
        { n: 2, title: 'Portal de exemplo', snippet: 'Resumo de busca: pedidos podem ser abertos pela internet.', url: 'https://example.org/servicos', kind: 'web' },
      )
      sources.forEach((s) => send('source', s))
      send('step', { id: 'answer', label: 'Escrevendo a resposta', status: 'running' })
      answer =
        'Pelo que encontrei, o prazo de atendimento é de **até 30 dias** [1].\n\n' +
        'Você pode:\n\n- abrir o pedido pela internet [2];\n- acompanhar o andamento pelo número de protocolo.\n\n' +
        '| Fase | Prazo |\n|---|---|\n| Triagem | 2 dias |\n| Execução | até 30 dias |'
      await stream(answer)
      send('step', { id: 'answer', label: 'Escrevendo a resposta', status: 'done' })
      send('suggestions', { items: ['Mostre no mapa', 'Abra um pedido para mim', 'Faça uma pergunta'] })
      break
    }
    case 'map': {
      await step('tool-geocode', 'Ferramenta: localizar pontos', 500)
      send('tool.display', {
        tool: 'geocode',
        display: {
          title: 'Pontos encontrados',
          points: [
            { lat: -22.9068, lon: -43.1729, label: 'Ponto A', description: 'Exemplo de ponto 1' },
            { lat: -22.9519, lon: -43.2105, label: 'Ponto B', description: 'Exemplo de ponto 2' },
            { lat: -22.9711, lon: -43.1822, label: 'Ponto C', description: 'Exemplo de ponto 3' },
          ],
          cards: [
            { title: 'Ponto A', subtitle: 'Aberto agora', body: 'Atendimento das 8h às 17h.', badges: ['acessível'] },
            { title: 'Ponto B', subtitle: 'Fecha às 16h', body: 'Leve um documento com foto.' },
          ],
        },
      })
      answer = 'Mostrei no mapa os três pontos mais próximos. O **Ponto A** está aberto agora.'
      await stream(answer)
      send('suggestions', { items: ['Qual o horário do Ponto B?'] })
      break
    }
    case 'proposal': {
      await step('draft', 'Montando a proposta')
      answer = 'Preparei o pedido. Confira o resumo e confirme para eu enviar.'
      await stream(answer)
      send('proposal', {
        id: randomUUID(),
        summary: 'Abrir pedido de serviço: limpeza de via, no endereço informado, com foto anexada.',
        expires_at: new Date(Date.now() + 10 * 60_000).toISOString(),
      })
      break
    }
    case 'confirmed':
      await step('write', 'Registrando o pedido', 700)
      answer = 'Pedido registrado. Protocolo **2026-000123**.'
      await stream(answer)
      break
    case 'cancelled':
      answer = 'Tudo bem, não enviei nada.'
      await stream(answer)
      break
    case 'question':
      answer = 'Preciso de um detalhe antes de seguir.'
      await stream(answer)
      send('question', { id: randomUUID(), text: 'Para qual região é o pedido?', options: ['Centro', 'Norte', 'Sul', 'Oeste'] })
      break
    case 'refusal':
      send('step', { id: 'scope', label: 'Checando o escopo', status: 'skipped' })
      send('refusal', { reason: 'out_of_scope', message: 'Esse assunto está fora do que eu consigo ajudar aqui.' })
      break
    case 'error':
      send('step', { id: 'answer', label: 'Escrevendo a resposta', status: 'running' })
      await sleep(400)
      send('error', { reason: 'model_error', message: 'O modelo não respondeu. Tente de novo.', ref: randomUUID().slice(0, 12) })
      break
  }

  if (answer) history.push({ role: 'assistant', content: answer, sources })
  chats.set(chatId, history)
  send('cost', { usd_micros: 1800 + Math.round(Math.random() * 900), tokens_in: 1200, tokens_out: 180 })
  send('done')
  res.end()
}

/** Responde com o status dado e o objeto em JSON. */
function json(res, status, obj) {
  res.writeHead(status, { 'Content-Type': 'application/json' })
  res.end(JSON.stringify(obj))
}

// Rotas: GET /health, GET /api/chats/{id} (404 se a conversa não existe na memória), POST /api/chat
// (422 para JSON inválido; senão SSE com `: ping` a cada 15 s) e 404 para o resto.
createServer(async (req, res) => {
  const url = new URL(req.url, `http://${req.headers.host}`)
  if (req.method === 'GET' && url.pathname === '/health') return json(res, 200, { status: 'ok', checks: { mock: true } })

  const m = url.pathname.match(/^\/api\/chats\/([^/]+)$/)
  if (req.method === 'GET' && m) {
    const id = decodeURIComponent(m[1])
    if (!chats.has(id)) return json(res, 404, { detail: { reason: 'not_found', message: 'Conversa não encontrada.' } })
    return json(res, 200, { chat_id: id, messages: chats.get(id) })
  }

  if (req.method === 'POST' && url.pathname === '/api/chat') {
    let raw = ''
    for await (const chunk of req) raw += chunk
    let body
    try {
      body = JSON.parse(raw)
    } catch {
      return json(res, 422, { detail: { reason: 'bad_json', message: 'Corpo inválido.' } })
    }
    res.writeHead(200, {
      'Content-Type': 'text/event-stream',
      'Cache-Control': 'no-cache',
      'X-Accel-Buffering': 'no',
    })
    const ping = setInterval(() => res.write(': ping\n\n'), 15_000)
    try {
      await runTurn(res, body)
    } finally {
      clearInterval(ping)
    }
    return
  }
  json(res, 404, { detail: 'Not Found' })
}).listen(PORT, () => console.log(`mock backend on http://localhost:${PORT}`))
