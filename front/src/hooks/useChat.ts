// Chat state: a pure reducer (events -> messages) plus a thin hook that runs turns.
import { useCallback, useEffect, useReducer, useRef } from 'react'
import { ApiError, getChat, streamTurn, type ButtonAction, type ChatHistory } from '../api/client'
import type { ChatEvent, DisplayPayload, SourceKind, StepStatus } from '../api/events'
import { MAX_QUESTION_OPTIONS, MAX_SUGGESTIONS } from '../config'

// ---------- state ----------

export interface Step {
  id: string
  label: string
  status: StepStatus
}

export interface Source {
  n: number
  title: string
  snippet: string
  url?: string | null
  kind: SourceKind
}

export interface ToolDisplayItem {
  tool: string
  display: DisplayPayload
}

export interface Question {
  id: string
  text: string
  options: string[]
  answered: boolean
}

export type ProposalState = 'pending' | 'confirmed' | 'cancelled'

export interface Proposal {
  id: string
  summary: string
  expiresAt: string
  state: ProposalState
}

export interface Cost {
  usdMicros: number
  tokensIn: number
  tokensOut: number
}

// streaming: turn running; done: got `done`; dropped: stream closed early;
// stopped: user aborted; failed: request rejected before streaming.
export type AssistantStatus = 'streaming' | 'done' | 'dropped' | 'stopped' | 'failed'

export interface UserMessage {
  role: 'user'
  id: string
  text: string
}

export interface AssistantMessage {
  role: 'assistant'
  id: string
  turnId?: string
  status: AssistantStatus
  text: string
  steps: Step[]
  sources: Source[] // sorted by n
  displays: ToolDisplayItem[]
  questions: Question[]
  proposal?: Proposal
  suggestions: string[]
  cost?: Cost
  refusal?: { reason: string; message: string }
  error?: { reason: string; message: string; ref?: string }
  lastSeq: number
}

export type ChatMessage = UserMessage | AssistantMessage

export interface ChatState {
  chatId: string | null
  messages: ChatMessage[]
  busy: boolean
}

export const initialChatState: ChatState = { chatId: null, messages: [], busy: false }

// ---------- actions ----------

export type ChatAction =
  | { type: 'send'; userId: string; assistantId: string; text: string }
  | { type: 'event'; assistantId: string; event: ChatEvent }
  | { type: 'end'; assistantId: string; outcome: 'ended' | 'dropped' | 'stopped' }
  | { type: 'fail'; assistantId: string; reason: string; message: string; ref?: string }
  | { type: 'proposal'; messageId: string; proposalId: string; state: ProposalState }
  | { type: 'answered'; messageId: string; questionId: string }
  | { type: 'load'; history: ChatHistory }
  | { type: 'reset' }

export function newAssistantMessage(id: string): AssistantMessage {
  return {
    role: 'assistant',
    id,
    status: 'streaming',
    text: '',
    steps: [],
    sources: [],
    displays: [],
    questions: [],
    suggestions: [],
    lastSeq: -1,
  }
}

function upsertBy<T>(list: T[], item: T, same: (a: T) => boolean): T[] {
  const i = list.findIndex(same)
  if (i === -1) return [...list, item]
  const next = list.slice()
  next[i] = item
  return next
}

/** Applies one SSE event to an assistant message (pure). */
export function applyEvent(msg: AssistantMessage, event: ChatEvent): AssistantMessage {
  // Drop duplicates / out-of-order replays when the server numbers events.
  if (event.seq > 0 && event.seq <= msg.lastSeq) return msg
  const m: AssistantMessage = { ...msg, lastSeq: Math.max(msg.lastSeq, event.seq) }
  if (event.turn_id && !m.turnId) m.turnId = event.turn_id

  switch (event.type) {
    case 'turn.start':
      return m
    case 'step': {
      const step: Step = { id: event.id, label: event.label, status: event.status }
      return { ...m, steps: upsertBy(m.steps, step, (s) => s.id === step.id) }
    }
    case 'text.delta':
      return { ...m, text: m.text + event.text }
    case 'source': {
      const src: Source = {
        n: event.n,
        title: event.title,
        snippet: event.snippet,
        url: event.url,
        kind: event.kind ?? 'doc',
      }
      const sources = upsertBy(m.sources, src, (s) => s.n === src.n).sort((a, b) => a.n - b.n)
      return { ...m, sources }
    }
    case 'tool.display':
      return { ...m, displays: [...m.displays, { tool: event.tool, display: event.display ?? {} }] }
    case 'question': {
      const options = (event.options ?? []).slice(0, MAX_QUESTION_OPTIONS)
      const q: Question = { id: event.id, text: event.text, options, answered: false }
      return { ...m, questions: upsertBy(m.questions, q, (x) => x.id === q.id) }
    }
    case 'proposal':
      return {
        ...m,
        proposal: { id: event.id, summary: event.summary, expiresAt: event.expires_at, state: 'pending' },
      }
    case 'suggestions':
      return { ...m, suggestions: (event.items ?? []).slice(0, MAX_SUGGESTIONS) }
    case 'cost':
      return {
        ...m,
        cost: { usdMicros: event.usd_micros, tokensIn: event.tokens_in, tokensOut: event.tokens_out },
      }
    case 'refusal':
      return { ...m, refusal: { reason: event.reason, message: event.message } }
    case 'error':
      return { ...m, error: { reason: event.reason, message: event.message, ref: event.ref } }
    case 'done':
      return { ...m, status: 'done' }
    default: {
      const exhaustive: never = event
      void exhaustive
      return m
    }
  }
}

function mapAssistant(
  state: ChatState,
  id: string,
  fn: (m: AssistantMessage) => AssistantMessage,
): ChatMessage[] {
  return state.messages.map((m) => (m.role === 'assistant' && m.id === id ? fn(m) : m))
}

function fromHistory(history: ChatHistory): ChatMessage[] {
  return history.messages.map((h, i): ChatMessage => {
    const id = `h-${i}`
    if (h.role === 'user') return { role: 'user', id, text: h.content }
    return {
      ...newAssistantMessage(id),
      status: 'done',
      text: h.content,
      sources: (h.sources ?? []).map((s, j) => ({
        n: s.n ?? j + 1,
        title: s.title,
        snippet: s.snippet,
        url: s.url,
        kind: s.kind ?? 'doc',
      })),
    }
  })
}

export function chatReducer(state: ChatState, action: ChatAction): ChatState {
  switch (action.type) {
    case 'send': {
      // A new turn closes open questions/suggestions of older messages.
      const messages = state.messages.map((m) =>
        m.role === 'assistant' && (m.suggestions.length || m.questions.some((q) => !q.answered))
          ? { ...m, suggestions: [], questions: m.questions.map((q) => ({ ...q, answered: true })) }
          : m,
      )
      return {
        ...state,
        busy: true,
        messages: [
          ...messages,
          { role: 'user', id: action.userId, text: action.text },
          newAssistantMessage(action.assistantId),
        ],
      }
    }
    case 'event': {
      const chatId =
        action.event.type === 'turn.start' && action.event.chat_id ? action.event.chat_id : state.chatId
      const done = action.event.type === 'done'
      return {
        ...state,
        chatId,
        busy: done ? false : state.busy,
        messages: mapAssistant(state, action.assistantId, (m) => applyEvent(m, action.event)),
      }
    }
    case 'end':
      return {
        ...state,
        busy: false,
        messages: mapAssistant(state, action.assistantId, (m) =>
          m.status !== 'streaming'
            ? m
            : { ...m, status: action.outcome === 'ended' ? 'done' : action.outcome },
        ),
      }
    case 'fail':
      return {
        ...state,
        busy: false,
        messages: mapAssistant(state, action.assistantId, (m) => ({
          ...m,
          status: 'failed',
          error: { reason: action.reason, message: action.message, ref: action.ref },
        })),
      }
    case 'proposal':
      return {
        ...state,
        messages: mapAssistant(state, action.messageId, (m) =>
          m.proposal && m.proposal.id === action.proposalId
            ? { ...m, proposal: { ...m.proposal, state: action.state } }
            : m,
        ),
      }
    case 'answered':
      return {
        ...state,
        messages: mapAssistant(state, action.messageId, (m) => ({
          ...m,
          questions: m.questions.map((q) => (q.id === action.questionId ? { ...q, answered: true } : q)),
        })),
      }
    case 'load':
      return { chatId: action.history.chat_id, messages: fromHistory(action.history), busy: false }
    case 'reset':
      return initialChatState
  }
}

// ---------- hook ----------

export function newId(): string {
  const c = globalThis.crypto
  if (c && typeof c.randomUUID === 'function') return c.randomUUID()
  // Fallback for non-secure contexts (plain http on a LAN IP): fill a v4 template.
  // 'x' = any nibble, 'y' = variant nibble (8, 9, a or b).
  const nibble = (): number => {
    if (c?.getRandomValues) return c.getRandomValues(new Uint8Array(1))[0] & 15
    return Math.floor(Math.random() * 16)
  }
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (ch) => {
    const n = nibble()
    return (ch === 'x' ? n : 8 + (n & 3)).toString(16)
  })
}

const CHAT_KEY = 'chat_id'

function readStoredChatId(): string | null {
  try {
    return localStorage.getItem(CHAT_KEY)
  } catch {
    return null
  }
}

function storeChatId(id: string | null) {
  try {
    if (id) localStorage.setItem(CHAT_KEY, id)
    else localStorage.removeItem(CHAT_KEY)
  } catch {
    // storage blocked: chat just won't survive a reload
  }
}

export interface SendOptions {
  action?: ButtonAction // forced by a button: "confirm" / "cancel"
}

export function useChat(opts: { restore?: boolean } = {}) {
  const restore = opts.restore ?? true
  const [state, dispatch] = useReducer(chatReducer, initialChatState)
  const abortRef = useRef<AbortController | null>(null)
  const stateRef = useRef(state)
  stateRef.current = state

  // Restore the last chat from the server (history is the source of truth).
  useEffect(() => {
    if (!restore) return
    const id = readStoredChatId()
    if (!id) return
    const ctrl = new AbortController()
    getChat(id, ctrl.signal)
      .then((history) => {
        if (!stateRef.current.messages.length) dispatch({ type: 'load', history })
      })
      .catch((err) => {
        if (err instanceof ApiError && err.status === 404) storeChatId(null)
      })
    return () => ctrl.abort()
  }, [restore])

  useEffect(() => {
    if (state.chatId) storeChatId(state.chatId)
  }, [state.chatId])

  useEffect(() => () => abortRef.current?.abort(), [])

  const send = useCallback(async (text: string, options: SendOptions = {}) => {
    const message = text.trim()
    if (!message || stateRef.current.busy) return
    const userId = newId() // also the client_message_id (idempotency key)
    const assistantId = newId()
    const ctrl = new AbortController()
    abortRef.current = ctrl
    dispatch({ type: 'send', userId, assistantId, text: message })
    try {
      const outcome = await streamTurn(
        {
          chat_id: stateRef.current.chatId,
          message,
          client_message_id: userId,
          ...(options.action ? { action: options.action } : {}),
        },
        { signal: ctrl.signal, onEvent: (event) => dispatch({ type: 'event', assistantId, event }) },
      )
      dispatch({ type: 'end', assistantId, outcome })
    } catch (err) {
      if (ctrl.signal.aborted) {
        dispatch({ type: 'end', assistantId, outcome: 'stopped' })
      } else if (err instanceof ApiError) {
        dispatch({ type: 'fail', assistantId, reason: err.reason, message: err.message, ref: err.ref })
      } else {
        dispatch({
          type: 'fail',
          assistantId,
          reason: 'network',
          message: 'Não consegui falar com o servidor. Confira a conexão e tente de novo.',
        })
      }
    } finally {
      if (abortRef.current === ctrl) abortRef.current = null
    }
  }, [])

  const stop = useCallback(() => abortRef.current?.abort(), [])

  const confirmProposal = useCallback(
    (messageId: string, proposalId: string) => {
      dispatch({ type: 'proposal', messageId, proposalId, state: 'confirmed' })
      return send('Confirmar', { action: 'confirm' })
    },
    [send],
  )

  const cancelProposal = useCallback(
    (messageId: string, proposalId: string) => {
      dispatch({ type: 'proposal', messageId, proposalId, state: 'cancelled' })
      return send('Cancelar', { action: 'cancel' })
    },
    [send],
  )

  const answerQuestion = useCallback(
    (messageId: string, questionId: string, answer: string) => {
      dispatch({ type: 'answered', messageId, questionId })
      return send(answer)
    },
    [send],
  )

  // After a dropped stream: reload what the server actually saved.
  const reload = useCallback(async () => {
    const id = stateRef.current.chatId
    if (!id || stateRef.current.busy) return
    try {
      dispatch({ type: 'load', history: await getChat(id) })
    } catch {
      // keep the local state
    }
  }, [])

  const reset = useCallback(() => {
    abortRef.current?.abort()
    storeChatId(null)
    dispatch({ type: 'reset' })
  }, [])

  return { state, send, stop, confirmProposal, cancelProposal, answerQuestion, reload, reset }
}

export type UseChat = ReturnType<typeof useChat>
