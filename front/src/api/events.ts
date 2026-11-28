// Tipos dos eventos SSE (Server-Sent Events) do chat do template. Espelho de backend/app/events.py;
// o contrato está em docs/CONTRATO.md. Só o chat React do template usa estes eventos; as telas do
// produto não os consomem.
// Para acrescentar um evento: crie a interface e inclua-a em ChatEvent e em KNOWN_EVENT_TYPES.

/** Campos comuns a todo evento: número de ordem no turno (`seq`) e id do turno. */
export interface Envelope {
  seq: number
  turn_id: string
}

export type StepStatus = 'running' | 'done' | 'skipped' | 'error'
export type SourceKind = 'doc' | 'web' | 'tool'

export interface TurnStartEvent extends Envelope {
  type: 'turn.start'
  chat_id: string
}

export interface StepEvent extends Envelope {
  type: 'step'
  id: string
  label: string
  status: StepStatus
}

export interface TextDeltaEvent extends Envelope {
  type: 'text.delta'
  text: string
}

export interface SourceEvent extends Envelope {
  type: 'source'
  n: number
  title: string
  snippet: string
  url?: string | null
  kind: SourceKind
}

// Objeto livre para a tela. As chaves conhecidas têm tipo; o resto aparece como dados brutos.
/** Um cartão de `tool.display.cards`. */
export interface CardItem {
  title: string
  subtitle?: string
  body?: string
  url?: string
  image?: string
  badges?: string[]
}

/** Tabela de `tool.display.table`. Cada linha vem como lista na ordem de `columns` ou como objeto indexado pelo nome da coluna. */
export interface TableData {
  columns: string[]
  rows: Array<Array<string | number | null> | Record<string, unknown>>
}

/** Ponto de `tool.display.points`, em graus decimais. A longitude pode vir como `lon` ou `lng`. */
export interface MapPoint {
  lat: number
  lon?: number
  lng?: number
  label?: string
  description?: string
}

export interface DisplayPayload {
  title?: string
  cards?: CardItem[]
  table?: TableData
  points?: MapPoint[]
  [key: string]: unknown
}

export interface ToolDisplayEvent extends Envelope {
  type: 'tool.display'
  tool: string
  display: DisplayPayload
}

export interface QuestionEvent extends Envelope {
  type: 'question'
  id: string
  text: string
  options?: string[]
}

/** Ação que espera confirmação; `expires_at` é a data e hora ISO 8601 em que a proposta vence. */
export interface ProposalEvent extends Envelope {
  type: 'proposal'
  id: string
  summary: string
  expires_at: string
}

export interface SuggestionsEvent extends Envelope {
  type: 'suggestions'
  items: string[]
}

/** Custo do turno: `usd_micros` em milionésimos de dólar e os tokens de entrada e de saída. */
export interface CostEvent extends Envelope {
  type: 'cost'
  usd_micros: number
  tokens_in: number
  tokens_out: number
}

export interface RefusalEvent extends Envelope {
  type: 'refusal'
  reason: string
  message: string
}

export interface ErrorEvent extends Envelope {
  type: 'error'
  reason: string
  message: string
  ref: string
}

export interface DoneEvent extends Envelope {
  type: 'done'
}

export type ChatEvent =
  | TurnStartEvent
  | StepEvent
  | TextDeltaEvent
  | SourceEvent
  | ToolDisplayEvent
  | QuestionEvent
  | ProposalEvent
  | SuggestionsEvent
  | CostEvent
  | RefusalEvent
  | ErrorEvent
  | DoneEvent

export type ChatEventType = ChatEvent['type']

// Lista de tipos aceitos: o backend pode criar tipos novos sem quebrar este front.
export const KNOWN_EVENT_TYPES = [
  'turn.start',
  'step',
  'text.delta',
  'source',
  'tool.display',
  'question',
  'proposal',
  'suggestions',
  'cost',
  'refusal',
  'error',
  'done',
] as const satisfies readonly ChatEventType[]

// Checagem na compilação: todo tipo de ChatEvent está na lista de aceitos.
type MissingFromAllowlist = Exclude<ChatEventType, (typeof KNOWN_EVENT_TYPES)[number]>
const allowlistIsComplete: [MissingFromAllowlist] extends [never] ? true : false = true
void allowlistIsComplete

const KNOWN = new Set<string>(KNOWN_EVENT_TYPES)

/** Diz se o valor é um dos tipos de evento de KNOWN_EVENT_TYPES. */
export function isKnownEventType(type: unknown): type is ChatEventType {
  return typeof type === 'string' && KNOWN.has(type)
}

/**
 * Converte o texto de um campo SSE `data:` em ChatEvent.
 * Não valida o resto do formato: completa `seq` com 0 e `turn_id` com '' quando faltam.
 * @param data JSON do evento.
 * @param fallbackType Nome da linha `event:`, usado quando o JSON não traz o campo `type`.
 * @returns O evento, ou `null` para JSON inválido, valor que não é objeto ou tipo desconhecido.
 */
export function parseEvent(data: string, fallbackType?: string): ChatEvent | null {
  let obj: unknown
  try {
    obj = JSON.parse(data)
  } catch {
    return null
  }
  if (!obj || typeof obj !== 'object' || Array.isArray(obj)) return null
  const record = obj as Record<string, unknown>
  const type = record.type ?? fallbackType
  if (!isKnownEventType(type)) return null
  // O backend é quem define e valida o formato; o front fica tolerante.
  return { seq: 0, turn_id: '', ...record, type } as ChatEvent
}
