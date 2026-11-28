// @vitest-environment node
import { describe, expect, it } from 'vitest'
import { readSSE, type SSEMessage } from './sse'
import { parseEvent } from './events'
import { streamOf } from '../test/sse-helpers'

async function collect(stream: ReadableStream<Uint8Array>, signal?: AbortSignal): Promise<SSEMessage[]> {
  const out: SSEMessage[] = []
  for await (const m of readSSE(stream, signal)) out.push(m)
  return out
}

const BODY =
  'data: {"type":"turn.start","seq":1,"turn_id":"t","chat_id":"c1"}\n\n' +
  ': ping\n\n' +
  'data: {"type":"text.delta","seq":2,"turn_id":"t","text":"Olá, ação 🚀 [1]"}\n\n' +
  'data: {"type":"done","seq":3,"turn_id":"t"}\n\n'

describe('readSSE', () => {
  it('parses multiple events in one chunk and ignores keepalive comments', async () => {
    const msgs = await collect(streamOf(BODY))
    expect(msgs).toHaveLength(3)
    expect(msgs.map((m) => JSON.parse(m.data).type)).toEqual(['turn.start', 'text.delta', 'done'])
    expect(msgs[0].event).toBe('message')
  })

  it.each([1, 2, 3, 7, 13, 64])('gives the same result when split every %i bytes', async (size) => {
    const msgs = await collect(streamOf(BODY, size))
    expect(msgs).toHaveLength(3)
    expect(JSON.parse(msgs[1].data).text).toBe('Olá, ação 🚀 [1]') // multibyte chars survive cuts
  })

  it('handles CRLF and CR line endings, including CR/LF split across chunks', async () => {
    const crlf = BODY.replace(/\n/g, '\r\n')
    for (const size of [1, 5, crlf.length]) {
      expect(await collect(streamOf(crlf, size))).toHaveLength(3)
    }
    const cr = BODY.replace(/\n/g, '\r')
    expect(await collect(streamOf(cr, 4))).toHaveLength(3)
  })

  it('joins multiple data lines and reads the event field', async () => {
    const msgs = await collect(streamOf('event: custom\ndata: a\ndata: b\n\n'))
    expect(msgs).toEqual([{ event: 'custom', data: 'a\nb' }])
  })

  it('drops a block cut by the end of the stream', async () => {
    const msgs = await collect(streamOf('data: {"type":"done"}\n\ndata: {"type":"text.del'))
    expect(msgs).toHaveLength(1)
  })

  it('rejects when aborted', async () => {
    const ctrl = new AbortController()
    let pull = 0
    const endless = new ReadableStream<Uint8Array>({
      pull(c) {
        pull++
        c.enqueue(new TextEncoder().encode(`data: {"n":${pull}}\n\n`))
        if (pull === 2) ctrl.abort()
        return new Promise((r) => setTimeout(r, 1))
      },
    })
    await expect(collect(endless, ctrl.signal)).rejects.toBeDefined()
  })
})

describe('parseEvent', () => {
  it('ignores unknown types and invalid JSON', () => {
    expect(parseEvent('{"type":"future.thing","seq":1}')).toBeNull()
    expect(parseEvent('not json')).toBeNull()
    expect(parseEvent('[1,2]')).toBeNull()
    expect(parseEvent('{"type":"done","seq":9,"turn_id":"t"}')).toEqual({ type: 'done', seq: 9, turn_id: 't' })
  })

  it('uses the SSE event name when the payload has no type', () => {
    expect(parseEvent('{"text":"x"}', 'text.delta')?.type).toBe('text.delta')
  })
})
