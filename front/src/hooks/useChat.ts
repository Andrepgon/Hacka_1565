// Estado do chat do template: um reducer puro (eventos viram mensagens) e um hook fino que roda os
// turnos, guarda o id da conversa no localStorage e restaura o histórico do servidor.
import { useCallback, useEffect, useReducer, useRef } from 'react'
import { ApiError, getChat, streamTurn, type ButtonAction, type ChatHistory } from '../api/client'
import type { ChatEvent, DisplayPayload, SourceKind, StepStatus } from '../api/events'
import { MAX_QUESTION_OPTIONS, MAX_SUGGESTIONS } from '../config'

// ---------- estado ----------

/** Passo do agente, juntado por `id` (o último status recebido vale). */
export interface Step {
  id: string
  label: string
  status: StepStatus
}

/** Fonte citada; `n` é o número que aparece como [n] no texto. */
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

/** Pergunta do agente; `answered` fica verdadeiro quando o usuário responde ou começa outro turno. */
export interface Question {
  id: string
  text: string
  options: string[]
  answered: boolean
}

export type ProposalState = 'pending' | 'confirmed' | 'cancelled'

/** Proposta de ação; `expiresAt` é a data e hora ISO 8601 do vencimento. */
export interface Proposal {
  id: string
  summary: string
  expiresAt: string
  state: ProposalState
}

/** Custo do turno; `usdMicros` em milionésimos de dólar. */
export interface Cost {
  usdMicros: number
  tokensIn: number
  tokensOut: number
}

// streaming: turno rodando; done: chegou `done`; dropped: o stream fechou antes;
// stopped: o usuário interrompeu; failed: o pedido foi recusado antes do stream começar.
export type AssistantStatus = 'streaming' | 'done' | 'dropped' | 'stopped' | 'failed'

export interface UserMessage {
  role: 'user'
  id: string
  text: string
}

/**
 * Resposta do agente montada evento a evento.
 * `lastSeq` é o maior `seq` já aplicado (-1 antes do primeiro evento); `sources` fica ordenada por `n`.
 */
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

/** Estado da tela: id da conversa (nulo antes do primeiro `turn.start`), mensagens e se há turno rodando. */
export interface ChatState {
  chatId: string | null
  messages: ChatMessage[]
  busy: boolean
}

export const initialChatState: ChatState = { chatId: null, messages: [], busy: false }

// ---------- ações do reducer ----------

export type ChatAction =
  | { type: 'send'; userId: string; assistantId: string; text: string }
  | { type: 'event'; assistantId: string; event: ChatEvent }
  | { type: 'end'; assistantId: string; outcome: 'ended' | 'dropped' | 'stopped' }
  | { type: 'fail'; assistantId: string; reason: string; message: string; ref?: string }
  | { type: 'proposal'; messageId: string; proposalId: string; state: ProposalState }
  | { type: 'answered'; messageId: string; questionId: string }
  | { type: 'load'; history: ChatHistory }
  | { type: 'reset' }

/** Cria uma resposta vazia em `streaming`, com `lastSeq` -1. */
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

/** Devolve uma lista nova com `item` no lugar do primeiro elemento em que `same` é verdadeiro, ou no fim se nenhum for. */
function upsertBy<T>(list: T[], item: T, same: (a: T) => boolean): T[] {
  const i = list.findIndex(same)
  if (i === -1) return [...list, item]
  const next = list.slice()
  next[i] = item
  return next
}

/**
 * Aplica um evento SSE a uma resposta do agente, sem alterar a original (função pura).
 * Passos, fontes e perguntas são juntados pelo id (fontes por `n`); opções e sugestões são cortadas
 * em MAX_QUESTION_OPTIONS e MAX_SUGGESTIONS; `done` muda o status para `done`.
 * @returns A resposta nova, ou a mesma `msg` quando o evento tem `seq` > 0 e não maior que `lastSeq`.
 */
export function applyEvent(msg: AssistantMessage, event: ChatEvent): AssistantMessage {
  // Descarta repetições e eventos fora de ordem quando o servidor numera os eventos.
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

/** Devolve as mensagens com `fn` aplicada só à resposta do agente de id `id`. */
function mapAssistant(
  state: ChatState,
  id: string,
  fn: (m: AssistantMessage) => AssistantMessage,
): ChatMessage[] {
  return state.messages.map((m) => (m.role === 'assistant' && m.id === id ? fn(m) : m))
}

/**
 * Converte o histórico do servidor em mensagens da tela, com ids `h-<posição>`.
 * Respostas do agente entram como `done`; fonte sem `n` recebe a posição + 1, e sem `kind` vira `doc`.
 */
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

/**
 * Reducer puro do chat: devolve o estado novo para cada ação.
 * - `send`: acrescenta a mensagem do usuário e uma resposta vazia, e marca `busy`.
 * - `event`: aplica o evento à resposta; `turn.start` define `chatId` e `done` libera `busy`.
 * - `end`: libera `busy` e fecha a resposta ainda em `streaming` como `done`, `dropped` ou `stopped`.
 * - `fail`: libera `busy` e marca a resposta como `failed` com o erro.
 * - `proposal` e `answered`: mudam o estado da proposta ou marcam a pergunta como respondida.
 * - `load`: troca tudo pelo histórico do servidor; `reset`: volta ao estado inicial.
 */
export function chatReducer(state: ChatState, action: ChatAction): ChatState {
  switch (action.type) {
    case 'send': {
      // Um turno novo fecha as perguntas e sugestões abertas das mensagens anteriores.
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

/** Gera um UUID v4 com `crypto.randomUUID` ou, sem ele, preenchendo o modelo v4 à mão. */
export function newId(): string {
  const c = globalThis.crypto
  if (c && typeof c.randomUUID === 'function') return c.randomUUID()
  // Alternativa para contextos não seguros (http puro num IP da rede local): preenche um modelo v4.
  // 'x' = qualquer dígito hexadecimal, 'y' = dígito da variante (8, 9, a ou b).
  /** Sorteia um número de 0 a 15, com `getRandomValues` quando existe e `Math.random` senão. */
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

/** Lê o id da última conversa no localStorage; `null` se não houver ou se o armazenamento estiver bloqueado. */
function readStoredChatId(): string | null {
  try {
    return localStorage.getItem(CHAT_KEY)
  } catch {
    return null
  }
}

/** Grava o id da conversa no localStorage, ou apaga quando `id` é nulo. */
function storeChatId(id: string | null) {
  try {
    if (id) localStorage.setItem(CHAT_KEY, id)
    else localStorage.removeItem(CHAT_KEY)
  } catch {
    // armazenamento bloqueado: a conversa só não sobrevive a recarregar a página
  }
}

/** Opções de `send`. */
export interface SendOptions {
  action?: ButtonAction // forced by a button: "confirm" / "cancel"
}

/**
 * Hook do chat: guarda o estado e expõe as ações que rodam turnos.
 * @param opts.restore Quando verdadeiro (padrão), carrega do servidor a conversa cujo id está no
 *   localStorage, desde que a tela ainda não tenha mensagens; um 404 apaga o id guardado.
 * @returns O estado e as funções `send`, `stop`, `confirmProposal`, `cancelProposal`,
 *   `answerQuestion`, `reload` e `reset`.
 */
export function useChat(opts: { restore?: boolean } = {}) {
  const restore = opts.restore ?? true
  const [state, dispatch] = useReducer(chatReducer, initialChatState)
  const abortRef = useRef<AbortController | null>(null)
  const stateRef = useRef(state)
  stateRef.current = state

  // Restaura a última conversa a partir do servidor (o histórico do servidor é a fonte da verdade).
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

  // Guarda o id da conversa no localStorage sempre que ele muda.
  useEffect(() => {
    if (state.chatId) storeChatId(state.chatId)
  }, [state.chatId])

  // Ao desmontar, interrompe o turno em andamento.
  useEffect(() => () => abortRef.current?.abort(), [])

  /**
   * Envia uma mensagem e roda o turno até o fim. Não faz nada com texto vazio ou com outro turno rodando.
   * Erro antes do stream vira resposta `failed` (motivo do servidor, ou `network` sem resposta);
   * cancelar vira `stopped`.
   * @param options.action Ação forçada por botão (`confirm` ou `cancel`), enviada no corpo do pedido.
   */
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

  /** Interrompe o turno em andamento, se houver. */
  const stop = useCallback(() => abortRef.current?.abort(), [])

  /** Marca a proposta como confirmada na tela e envia "Confirmar" com a ação forçada `confirm`. */
  const confirmProposal = useCallback(
    (messageId: string, proposalId: string) => {
      dispatch({ type: 'proposal', messageId, proposalId, state: 'confirmed' })
      return send('Confirmar', { action: 'confirm' })
    },
    [send],
  )

  /** Marca a proposta como cancelada na tela e envia "Cancelar" com a ação forçada `cancel`. */
  const cancelProposal = useCallback(
    (messageId: string, proposalId: string) => {
      dispatch({ type: 'proposal', messageId, proposalId, state: 'cancelled' })
      return send('Cancelar', { action: 'cancel' })
    },
    [send],
  )

  /** Marca a pergunta como respondida e envia a resposta como mensagem comum. */
  const answerQuestion = useCallback(
    (messageId: string, questionId: string, answer: string) => {
      dispatch({ type: 'answered', messageId, questionId })
      return send(answer)
    },
    [send],
  )

  /**
   * Depois de um stream que caiu, troca a conversa pelo que o servidor salvou de fato.
   * Não faz nada sem `chatId` ou com turno rodando; se a busca falhar, mantém o estado local.
   */
  const reload = useCallback(async () => {
    const id = stateRef.current.chatId
    if (!id || stateRef.current.busy) return
    try {
      dispatch({ type: 'load', history: await getChat(id) })
    } catch {
      // mantém o estado local
    }
  }, [])

  /** Começa uma conversa nova: interrompe o turno, apaga o id guardado e limpa a tela. */
  const reset = useCallback(() => {
    abortRef.current?.abort()
    storeChatId(null)
    dispatch({ type: 'reset' })
  }, [])

  return { state, send, stop, confirmProposal, cancelProposal, answerQuestion, reload, reset }
}

export type UseChat = ReturnType<typeof useChat>
