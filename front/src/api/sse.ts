// Leitor mínimo de SSE (Server-Sent Events, eventos enviados pelo servidor) sobre o corpo de um
// fetch. Ao contrário do EventSource do navegador, aceita POST. Faz parte do chat React do
// template, que não é tela do produto.

/** Um bloco SSE completo: o nome do evento e o texto do campo `data`. */
export interface SSEMessage {
  event: string // "message" when the server sends no `event:` line
  data: string
}

const LINE_BREAK = /\r\n|\r|\n/
const FIELD_LINE = /^([^:]*)(?::(.*))?$/s

/** Devolve o motivo do cancelamento do sinal, ou um `DOMException` AbortError quando o sinal não traz motivo. */
function abortReason(signal: AbortSignal): unknown {
  return signal.reason ?? new DOMException('Aborted', 'AbortError')
}

/** Junta os campos de um bloco SSE; a linha em branco fecha o bloco e devolve a mensagem. */
class BlockBuilder {
  private name = ''
  private data: string[] = []

  /**
   * Recebe uma linha já sem a quebra de linha.
   * @returns A mensagem quando a linha em branco fecha um bloco com `data`; `null` nos outros casos.
   */
  feed(line: string): SSEMessage | null {
    if (line.length === 0) return this.flush()
    if (line[0] === ':') return null // comment / keepalive
    const [, key, raw = ''] = FIELD_LINE.exec(line) ?? []
    const value = raw.replace(/^ /, '') // the spec strips exactly one space
    if (key === 'data') this.data.push(value)
    else if (key === 'event') this.name = value
    // `id` e `retry` são ignorados: não há reconexão automática (quem chama recarrega o histórico).
    return null
  }

  /**
   * Fecha o bloco atual e zera o estado.
   * @returns A mensagem, com evento `message` quando o bloco não teve linha `event:`; `null` se o bloco não teve `data`.
   */
  private flush(): SSEMessage | null {
    const out = this.data.length > 0 ? { event: this.name || 'message', data: this.data.join('\n') } : null
    this.name = ''
    this.data = []
    return out
  }
}

/** Devolve uma promise que rejeita com o motivo do cancelamento quando o sinal é abortado e nunca resolve. */
function rejectOnAbort(signal: AbortSignal): Promise<never> {
  const p = new Promise<never>((_, reject) => {
    signal.addEventListener('abort', () => reject(abortReason(signal)), { once: true })
  })
  p.catch(() => {}) // observed through Promise.race; avoid an unhandled rejection
  return p
}

/**
 * Lê o corpo SSE e entrega uma SSEMessage por bloco terminado em linha em branco, na ordem do stream.
 * - Aceita LF, CRLF e CR. Um CR no fim de um pedaço fica guardado até o próximo pedaço mostrar se
 *   vem um LF depois dele.
 * - Comentários (`: ping`) e blocos sem `data:` são ignorados.
 * - Um bloco cortado pelo fim do stream é descartado, nunca entregue pela metade.
 * - Abortar o sinal cancela o leitor e rejeita com o motivo do cancelamento.
 * @param body Corpo da resposta do fetch, em bytes UTF-8.
 * @param signal Sinal opcional para cancelar a leitura.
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
      // O stream terminou logo depois de um CR: essa linha está completa.
      const msg = block.feed(pending.slice(0, -1))
      if (msg) yield msg
    }
    // Qualquer outra sobra (linha incompleta ou bloco aberto) é descartada de propósito.
  } finally {
    if (signal?.aborted) await reader.cancel(abortReason(signal)).catch(() => {})
    try {
      reader.releaseLock()
    } catch {
      // a trava já tinha sido liberada
    }
  }
}
