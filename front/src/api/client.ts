// HTTP client for the backend contract (templates/CONTRATO.md).
import { parseEvent, type ChatEvent, type SourceKind } from './events'
import { readSSE } from './sse'
import { API_URL } from '../config'

export class ApiError extends Error {
  readonly status: number
  readonly reason: string
  readonly ref?: string

  constructor(status: number, reason: string, message: string, ref?: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.reason = reason
    this.ref = ref
  }
}

// The only actions a client may force (backend actions.BUTTON_ACTIONS); others get 422.
export type ButtonAction = 'confirm' | 'cancel'

export interface TurnRequest {
  chat_id?: string | null
  message: string
  client_message_id: string
  action?: ButtonAction
}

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

export interface ChatHistory {
  chat_id: string
  messages: HistoryMessage[]
}

export interface Health {
  status: 'ok' | 'degraded'
  checks: Record<string, unknown>
}

function url(path: string): string {
  return `${API_URL}${path}`
}

async function toApiError(res: Response): Promise<ApiError> {
  let reason = `http_${res.status}`
  let message = res.statusText || 'Erro ao falar com o servidor.'
  let ref: string | undefined
  try {
    const body = (await res.json()) as Record<string, unknown>
    // Accept {reason, message, ref} and FastAPI's {detail}
    const detail = body.detail
    const src = (detail && typeof detail === 'object' ? detail : body) as Record<string, unknown>
    if (typeof src.reason === 'string') reason = src.reason
    if (typeof src.message === 'string') message = src.message
    else if (typeof detail === 'string') message = detail
    if (typeof src.ref === 'string') ref = src.ref
  } catch {
    // non-JSON error body
  }
  return new ApiError(res.status, reason, message, ref)
}

export async function getChat(chatId: string, signal?: AbortSignal): Promise<ChatHistory> {
  const res = await fetch(url(`/api/chats/${encodeURIComponent(chatId)}`), {
    headers: { Accept: 'application/json' },
    signal,
  })
  if (!res.ok) throw await toApiError(res)
  return (await res.json()) as ChatHistory
}

export async function getHealth(signal?: AbortSignal): Promise<Health> {
  const res = await fetch(url('/health'), { signal })
  if (!res.ok) throw await toApiError(res)
  return (await res.json()) as Health
}

/**
 * Runs one chat turn. Calls onEvent for each known event, in order.
 * Returns 'ended' after `done`, 'dropped' if the stream closes first (no retry:
 * the caller should reload history instead). Abort rethrows the abort reason.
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
  // A refusal may arrive as a short SSE body with a 4xx status: read it like any stream.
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
