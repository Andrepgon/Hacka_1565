// SSE event types. Mirrors backend app/events.py (see templates/CONTRATO.md).
// To add an event: add an interface, include it in ChatEvent and in KNOWN_EVENT_TYPES.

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

// Free-form object for the UI. Known keys are typed; anything else is shown as raw data.
export interface CardItem {
  title: string
  subtitle?: string
  body?: string
  url?: string
  image?: string
  badges?: string[]
}

export interface TableData {
  columns: string[]
  rows: Array<Array<string | number | null> | Record<string, unknown>>
}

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

// Allowlist: the backend may add new types without breaking this front.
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

// Compile-time check: every ChatEvent type is in the allowlist.
type MissingFromAllowlist = Exclude<ChatEventType, (typeof KNOWN_EVENT_TYPES)[number]>
const allowlistIsComplete: [MissingFromAllowlist] extends [never] ? true : false = true
void allowlistIsComplete

const KNOWN = new Set<string>(KNOWN_EVENT_TYPES)

export function isKnownEventType(type: unknown): type is ChatEventType {
  return typeof type === 'string' && KNOWN.has(type)
}

/**
 * Parse one SSE `data:` payload. Returns null for invalid JSON or unknown types.
 * `fallbackType` covers servers that send `event: <name>` instead of a `type` field.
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
  // The backend is the source of shape (validated there); keep the front lenient.
  return { seq: 0, turn_id: '', ...record, type } as ChatEvent
}
