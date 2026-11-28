// Cliente HTTP do chat do template: POST /api/chat em SSE, GET /api/chats/{id} e GET /health.
// O contrato está em docs/CONTRATO.md; do lado do servidor, quem atende é backend/app/api/chat.py.
import { parseEvent, type ChatEvent, type SourceKind } from './events'
import { readSSE } from './sse'
import { API_URL } from '../config'

/** Erro de uma chamada HTTP: o status, o motivo curto (`reason`), a mensagem para a tela e o código de suporte (`ref`). */
export class ApiError extends Error {
  readonly status: number
  readonly reason: string
  readonly ref?: string

  /**
   * @param status Status HTTP da resposta.
   * @param reason Motivo curto, como `rate_limited`, `bad_response` ou `http_<status>`.
   * @param message Texto que a tela mostra.
   * @param ref Código para suporte, quando o servidor manda.
   */
  constructor(status: number, reason: string, message: string, ref?: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.reason = reason
    this.ref = ref
  }
}

// As únicas ações que o cliente pode forçar (BUTTON_ACTIONS em backend/app/agent/actions.py); outras voltam 422.
export type ButtonAction = 'confirm' | 'cancel'

/** Corpo de POST /api/chat. `client_message_id` identifica a mensagem; `chat_id` nulo abre uma conversa nova. */
export interface TurnRequest {
  chat_id?: string | null
  message: string
  client_message_id: string
  action?: ButtonAction
}

/** Fim de um turno: `ended` quando chegou `done`, `dropped` quando o stream fechou antes. */
export type TurnOutcome = 'ended' | 'dropped'

export interface HistorySource {
  n?: number
  title: string
  snippet: string
  url?: string | null
  kind?: SourceKind
}

export interface HistoryMessage {
  role: 'user' | 'assistant' | string
  content: string
  sources?: HistorySource[]
}

/** Resposta de GET /api/chats/{id}: as mensagens salvas no servidor, em ordem. */
export interface ChatHistory {
  chat_id: string
  messages: HistoryMessage[]
}

export interface Health {
  status: 'ok' | 'degraded'
  checks: Record<string, unknown>
}

/** Monta a URL completa juntando API_URL (vazio = mesma origem) e o caminho. */
function url(path: string): string {
  return `${API_URL}${path}`
}

/**
 * Transforma uma resposta de erro em ApiError.
 * Lê `{reason, message, ref}` do corpo ou de `detail` (formato do FastAPI). Sem corpo JSON, usa
 * `http_<status>` como motivo e o texto do status (ou uma mensagem padrão) como mensagem.
 */
async function toApiError(res: Response): Promise<ApiError> {
  let reason = `http_${res.status}`
  let message = res.statusText || 'Erro ao falar com o servidor.'
  let ref: string | undefined
  try {
    const body = (await res.json()) as Record<string, unknown>
    // Aceita {reason, message, ref} e o {detail} do FastAPI.
    const detail = body.detail
    const src = (detail && typeof detail === 'object' ? detail : body) as Record<string, unknown>
    if (typeof src.reason === 'string') reason = src.reason
    if (typeof src.message === 'string') message = src.message
    else if (typeof detail === 'string') message = detail
    if (typeof src.ref === 'string') ref = src.ref
  } catch {
    // corpo de erro que não é JSON
  }
  return new ApiError(res.status, reason, message, ref)
}

/**
 * Busca no servidor o histórico salvo de uma conversa (GET /api/chats/{id}).
 * @throws ApiError quando a resposta não é 2xx (404 se a conversa não existe).
 */
export async function getChat(chatId: string, signal?: AbortSignal): Promise<ChatHistory> {
  const res = await fetch(url(`/api/chats/${encodeURIComponent(chatId)}`), {
    headers: { Accept: 'application/json' },
    signal,
  })
  if (!res.ok) throw await toApiError(res)
  return (await res.json()) as ChatHistory
}

/**
 * Consulta GET /health e devolve o status (`ok` ou `degraded`) com as checagens.
 * @throws ApiError quando a resposta não é 2xx.
 */
export async function getHealth(signal?: AbortSignal): Promise<Health> {
  const res = await fetch(url('/health'), { signal })
  if (!res.ok) throw await toApiError(res)
  return (await res.json()) as Health
}

/**
 * Roda um turno do chat (POST /api/chat) e chama `onEvent` para cada evento conhecido, na ordem.
 * Eventos de tipo desconhecido ou com JSON inválido são pulados.
 * @returns `ended` depois de `done`; `dropped` se o stream fechar antes ou a rede cair no meio. Não
 *   tenta de novo: quem chama deve recarregar o histórico.
 * @throws ApiError quando a resposta não é SSE (com o erro do servidor se o status não for 2xx, ou
 *   `bad_response` se for). Uma recusa com status 4xx em corpo SSE é lida como stream normal.
 * @throws O motivo do cancelamento, quando `signal` é abortado.
 */
export async function streamTurn(
  request: TurnRequest,
  opts: { onEvent: (event: ChatEvent) => void; signal?: AbortSignal },
): Promise<TurnOutcome> {
  const res = await fetch(url('/api/chat'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
    body: JSON.stringify(request),
    signal: opts.signal,
  })
  const isStream = (res.headers.get('content-type') ?? '').includes('text/event-stream')
  // Uma recusa pode chegar como corpo SSE curto com status 4xx: é lida como qualquer stream.
  if (!isStream || !res.body) {
    if (!res.ok) throw await toApiError(res)
    throw new ApiError(res.status, 'bad_response', 'O servidor não respondeu em streaming.')
  }

  try {
    for await (const msg of readSSE(res.body, opts.signal)) {
      const event = parseEvent(msg.data, msg.event !== 'message' ? msg.event : undefined)
      if (!event) continue // unknown type or invalid JSON
      opts.onEvent(event)
      if (event.type === 'done') return 'ended'
    }
  } catch (err) {
    if (opts.signal?.aborted) throw err
    return 'dropped' // network failure mid-stream
  }
  return 'dropped'
}
