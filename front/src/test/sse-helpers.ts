// Funções de apoio para fingir um corpo SSE nos testes.

/**
 * Monta o texto SSE com um bloco `data:` por evento.
 * @param keepalive Quando verdadeiro (padrão), põe um comentário `: ping` antes do segundo evento.
 */
export function sseBody(events: Array<Record<string, unknown>>, { keepalive = true } = {}): string {
  return events
    .map((e, i) => (keepalive && i === 1 ? ': ping\n\n' : '') + `data: ${JSON.stringify(e)}\n\n`)
    .join('')
}

/** Devolve um ReadableStream com o texto em pedaços de `size` BYTES (corta caracteres multibyte de propósito); sem `size`, um pedaço só. */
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
/** Cria um evento do turno `t1` com `seq` crescente a cada chamada e os campos dados. */
export function ev(type: string, fields: Record<string, unknown> = {}) {
  seq += 1
  return { type, seq, turn_id: 't1', ...fields }
}
/** Zera o contador de `seq` usado por `ev`. */
export function resetSeq() {
  seq = 0
}
