// Minimal SSE reader over a fetch body (POST works, unlike EventSource).

export interface SSEMessage {
  event: string // "message" when the server sends no `event:` line
  data: string
}

const LINE_BREAK = /\r\n|\r|\n/
const FIELD_LINE = /^([^:]*)(?::(.*))?$/s

function abortReason(signal: AbortSignal): unknown {
  return signal.reason ?? new DOMException('Aborted', 'AbortError')
}

/** Collects the fields of one block; a blank line hands back the message. */
class BlockBuilder {
  private name = ''
  private data: string[] = []

  feed(line: string): SSEMessage | null {
    if (line.length === 0) return this.flush()
    if (line[0] === ':') return null // comment / keepalive
    const [, key, raw = ''] = FIELD_LINE.exec(line) ?? []
    const value = raw.replace(/^ /, '') // the spec strips exactly one space
    if (key === 'data') this.data.push(value)
    else if (key === 'event') this.name = value
    // id / retry are ignored: no automatic reconnection (the caller reloads history)
    return null
  }

  private flush(): SSEMessage | null {
    const out = this.data.length > 0 ? { event: this.name || 'message', data: this.data.join('\n') } : null
    this.name = ''
    this.data = []
    return out
  }
}

/** A promise that rejects when the signal aborts (never resolves). */
function rejectOnAbort(signal: AbortSignal): Promise<never> {
  const p = new Promise<never>((_, reject) => {
    signal.addEventListener('abort', () => reject(abortReason(signal)), { once: true })
  })
  p.catch(() => {}) // observed through Promise.race; avoid an unhandled rejection
  return p
}

/**
 * Yields one SSEMessage per blank-line-terminated block.
 * - Handles LF, CRLF and CR. A CR at the end of a chunk is held back until the
 *   next chunk shows whether an LF follows it.
 * - Comments (`: ping`) and blocks without `data:` are ignored.
 * - A block cut by the end of the stream is dropped, never delivered truncated.
 * - Aborting the signal cancels the reader and rejects with the abort reason.
 */
export async function* readSSE(
  body: ReadableStream<Uint8Array>,
  signal?: AbortSignal,
): AsyncGenerator<SSEMessage> {
  if (signal?.aborted) throw abortReason(signal)
  const reader = body.getReader()
  const decoder = new TextDecoder('utf-8') // stream mode keeps split multibyte chars intact
  const block = new BlockBuilder()
  const aborted = signal ? rejectOnAbort(signal) : null
  let pending = ''

  try {
    for (;;) {
      const chunk = await (aborted ? Promise.race([reader.read(), aborted]) : reader.read())
      if (signal?.aborted) throw abortReason(signal)
      if (chunk.done) break
      pending += decoder.decode(chunk.value, { stream: true })
      const holdCR = pending.endsWith('\r')
      const lines = (holdCR ? pending.slice(0, -1) : pending).split(LINE_BREAK)
      pending = (lines.pop() ?? '') + (holdCR ? '\r' : '')
      for (const line of lines) {
        const msg = block.feed(line)
        if (msg) yield msg
      }
    }
    if (pending.endsWith('\r')) {
      // The stream ended right after a CR: that line is complete.
      const msg = block.feed(pending.slice(0, -1))
      if (msg) yield msg
    }
    // Any other leftover (partial line or open block) is intentionally discarded.
  } finally {
    if (signal?.aborted) await reader.cancel(abortReason(signal)).catch(() => {})
    try {
      reader.releaseLock()
    } catch {
      // already released
    }
  }
}
