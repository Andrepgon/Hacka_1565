// Helpers to fake an SSE body in tests.
export function sseBody(events: Array<Record<string, unknown>>, { keepalive = true } = {}): string {
  return events
    .map((e, i) => (keepalive && i === 1 ? ': ping\n\n' : '') + `data: ${JSON.stringify(e)}\n\n`)
    .join('')
}

/** Splits text into chunks of `size` BYTES (cuts multibyte chars on purpose). */
export function streamOf(text: string, size = Infinity): ReadableStream<Uint8Array> {
  const bytes = new TextEncoder().encode(text)
  const chunks: Uint8Array[] = []
  const step = Number.isFinite(size) ? size : bytes.length || 1
  for (let i = 0; i < bytes.length; i += step) chunks.push(bytes.slice(i, i + step))
  return new ReadableStream({
    start(controller) {
      chunks.forEach((c) => controller.enqueue(c))
      controller.close()
    },
  })
}

let seq = 0
export function ev(type: string, fields: Record<string, unknown> = {}) {
  seq += 1
  return { type, seq, turn_id: 't1', ...fields }
}
export function resetSeq() {
  seq = 0
}
