import { beforeEach, describe, expect, it } from 'vitest'
import type { ChatEvent } from '../api/events'
import { chatReducer, initialChatState, newId, type AssistantMessage, type ChatState } from './useChat'
import { ev, resetSeq } from '../test/sse-helpers'

const A = 'assistant-1'

function run(events: Array<Record<string, unknown>>, state: ChatState = initialChatState): ChatState {
  let s = chatReducer(state, { type: 'send', userId: 'u-1', assistantId: A, text: 'Oi' })
  for (const e of events) s = chatReducer(s, { type: 'event', assistantId: A, event: e as unknown as ChatEvent })
  return s
}

function assistant(s: ChatState): AssistantMessage {
  const m = s.messages.find((x) => x.id === A)
  if (!m || m.role !== 'assistant') throw new Error('no assistant message')
  return m
}

describe('chatReducer', () => {
  beforeEach(resetSeq)

  it('builds a full turn: steps merged by id, live text, sources by n, displays, suggestions, cost', () => {
    const s = run([
      ev('turn.start', { chat_id: 'chat-9' }),
      ev('step', { id: 'route', label: 'Entendendo o pedido', status: 'running' }),
      ev('step', { id: 'route', label: 'Entendendo o pedido', status: 'done' }),
      ev('step', { id: 'search', label: 'Buscando nos documentos', status: 'running' }),
      ev('source', { n: 2, title: 'Doc B', snippet: 'b', kind: 'doc' }),
      ev('source', { n: 1, title: 'Doc A', snippet: 'a', kind: 'web', url: 'https://example.org' }),
      ev('step', { id: 'search', label: 'Buscando nos documentos', status: 'done' }),
      ev('text.delta', { text: 'Segundo a norma [1], ' }),
      ev('text.delta', { text: 'o prazo é 30 dias [2].' }),
      ev('tool.display', { tool: 'geocode', display: { points: [{ lat: -22.9, lon: -43.2, label: 'Ponto' }] } }),
      ev('suggestions', { items: ['Ver no mapa', 'Abrir pedido'] }),
      ev('cost', { usd_micros: 1234, tokens_in: 100, tokens_out: 50 }),
      ev('done'),
    ])
    const m = assistant(s)
    expect(s.chatId).toBe('chat-9')
    expect(s.busy).toBe(false)
    expect(m.status).toBe('done')
    expect(m.turnId).toBe('t1')
    expect(m.text).toBe('Segundo a norma [1], o prazo é 30 dias [2].')
    expect(m.steps).toEqual([
      { id: 'route', label: 'Entendendo o pedido', status: 'done' },
      { id: 'search', label: 'Buscando nos documentos', status: 'done' },
    ])
    expect(m.sources.map((x) => x.n)).toEqual([1, 2])
    expect(m.displays[0].tool).toBe('geocode')
    expect(m.suggestions).toEqual(['Ver no mapa', 'Abrir pedido'])
    expect(m.cost).toEqual({ usdMicros: 1234, tokensIn: 100, tokensOut: 50 })
    expect(s.messages[0]).toEqual({ role: 'user', id: 'u-1', text: 'Oi' })
  })

  it('keeps text live while streaming', () => {
    const s = run([ev('turn.start', { chat_id: 'c' }), ev('text.delta', { text: 'Par' })])
    expect(s.busy).toBe(true)
    expect(assistant(s).status).toBe('streaming')
    expect(assistant(s).text).toBe('Par')
  })

  it('records error then done; ended outcome keeps status done', () => {
    let s = run([
      ev('turn.start', { chat_id: 'c' }),
      ev('step', { id: 'answer', label: 'Respondendo', status: 'running' }),
      ev('error', { reason: 'model_error', message: 'Falhou', ref: 'abc123' }),
      ev('done'),
    ])
    s = chatReducer(s, { type: 'end', assistantId: A, outcome: 'ended' })
    const m = assistant(s)
    expect(m.error).toEqual({ reason: 'model_error', message: 'Falhou', ref: 'abc123' })
    expect(m.status).toBe('done')
    expect(m.steps[0].status).toBe('running') // UI shows it as "interrompido"
    expect(s.busy).toBe(false)
  })

  it('marks a turn dropped when the stream closes before done', () => {
    let s = run([ev('turn.start', { chat_id: 'c' }), ev('text.delta', { text: 'meio' })])
    s = chatReducer(s, { type: 'end', assistantId: A, outcome: 'dropped' })
    expect(assistant(s).status).toBe('dropped')
    expect(s.busy).toBe(false)
  })

  it('handles a proposal and its confirmation', () => {
    let s = run([
      ev('turn.start', { chat_id: 'c' }),
      ev('proposal', { id: 'p1', summary: 'Abrir pedido de serviço', expires_at: '2099-01-01T00:00:00Z' }),
      ev('done'),
    ])
    expect(assistant(s).proposal).toEqual({
      id: 'p1',
      summary: 'Abrir pedido de serviço',
      expiresAt: '2099-01-01T00:00:00Z',
      state: 'pending',
    })
    s = chatReducer(s, { type: 'proposal', messageId: A, proposalId: 'p1', state: 'confirmed' })
    expect(assistant(s).proposal?.state).toBe('confirmed')
    // other ids are ignored
    s = chatReducer(s, { type: 'proposal', messageId: A, proposalId: 'other', state: 'cancelled' })
    expect(assistant(s).proposal?.state).toBe('confirmed')
  })

  it('stores questions and refusal', () => {
    const s = run([
      ev('question', { id: 'q1', text: 'Qual bairro?', options: ['Centro', 'Outro'] }),
      ev('refusal', { reason: 'out_of_scope', message: 'Fora do escopo' }),
      ev('done'),
    ])
    const m = assistant(s)
    expect(m.questions).toEqual([{ id: 'q1', text: 'Qual bairro?', options: ['Centro', 'Outro'], answered: false }])
    expect(m.refusal?.reason).toBe('out_of_scope')
  })

  it('caps suggestions at 3 and question options at 4', () => {
    const many = ['a', 'b', 'c', 'd', 'e', 'f']
    const s = run([ev('suggestions', { items: many }), ev('question', { id: 'q', text: '?', options: many })])
    expect(assistant(s).suggestions).toEqual(['a', 'b', 'c'])
    expect(assistant(s).questions[0].options).toEqual(['a', 'b', 'c', 'd'])
  })

  it('ignores replayed events (seq not increasing)', () => {
    const delta = ev('text.delta', { text: 'a' })
    const s = run([delta, delta])
    expect(assistant(s).text).toBe('a')
  })

  it('a new turn clears old suggestions and closes old questions', () => {
    let s = run([ev('suggestions', { items: ['x'] }), ev('question', { id: 'q', text: '?' }), ev('done')])
    s = chatReducer(s, { type: 'send', userId: 'u2', assistantId: 'a2', text: 'x' })
    expect(assistant(s).suggestions).toEqual([])
    expect(assistant(s).questions[0].answered).toBe(true)
    expect(s.messages).toHaveLength(4)
  })

  it('loads history', () => {
    const s = chatReducer(initialChatState, {
      type: 'load',
      history: {
        chat_id: 'c1',
        messages: [
          { role: 'user', content: 'oi' },
          { role: 'assistant', content: 'olá [1]', sources: [{ title: 'T', snippet: 's' }] },
        ],
      },
    })
    expect(s.chatId).toBe('c1')
    expect(s.messages[1]).toMatchObject({ role: 'assistant', status: 'done', text: 'olá [1]' })
    expect((s.messages[1] as AssistantMessage).sources[0]).toMatchObject({ n: 1, kind: 'doc' })
  })

  it('newId returns a UUID v4', () => {
    expect(newId()).toMatch(/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/)
  })
})
