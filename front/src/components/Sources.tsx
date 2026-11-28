// Lista numerada das fontes citadas; clicar em [n] no texto rola até aqui e faz o item piscar.
import type { Source } from '../hooks/useChat'

const KIND_LABEL: Record<Source['kind'], string> = { doc: 'documento', web: 'web', tool: 'ferramenta' }

/** Devolve o id HTML do item da fonte `n` da mensagem, no formato `src-<mensagem>-<n>`. */
export function sourceAnchorId(messageId: string, n: number) {
  return `src-${messageId}-${n}`
}

/**
 * Valida a URL de uma fonte. Só aceita URL absoluta (não resolve caminho relativo).
 * @returns A URL, se o protocolo for http ou https; `null` nos outros casos.
 */
function safeUrl(url?: string | null): string | null {
  if (!url) return null
  try {
    const u = new URL(url)
    return u.protocol === 'http:' || u.protocol === 'https:' ? u.href : null
  } catch {
    return null
  }
}

/** Devolve o domínio da URL sem `www.`, ou a própria URL se ela não puder ser lida. */
function hostOf(url: string) {
  try {
    return new URL(url).hostname.replace(/^www\./, '')
  } catch {
    return url
  }
}

/**
 * Lista as fontes de uma mensagem; não desenha nada sem fontes.
 * A lista começa aberta com até 3 fontes. Trecho de fonte web aparece sem aspas, os outros entre aspas.
 */
export function Sources({ messageId, sources }: { messageId: string; sources: Source[] }) {
  if (!sources.length) return null
  return (
    <details className="group mt-3" open={sources.length <= 3}>
      <summary className="cursor-pointer list-none text-sm text-muted hover:text-fg">
        <span aria-hidden className="mr-1 inline-block transition-transform group-open:rotate-90">›</span>
        Fontes ({sources.length})
      </summary>
      <ol className="mt-2 space-y-2">
        {sources.map((s) => {
          const href = safeUrl(s.url)
          return (
            <li
              key={s.n}
              id={sourceAnchorId(messageId, s.n)}
              className="flex gap-2.5 rounded-xl border border-border bg-surface p-2.5 text-sm"
            >
              <span className="cite mt-0.5 shrink-0" aria-hidden>
                {s.n}
              </span>
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-baseline gap-x-2">
                  {href ? (
                    <a href={href} target="_blank" rel="noopener noreferrer" className="font-medium hover:underline">
                      {s.title || hostOf(href)}
                    </a>
                  ) : (
                    <span className="font-medium">{s.title}</span>
                  )}
                  <span className="text-xs text-muted">
                    {KIND_LABEL[s.kind] ?? s.kind}
                    {href && s.kind === 'web' ? ` · ${hostOf(href)}` : ''}
                  </span>
                </div>
                {s.snippet && (
                  <p className="mt-1 line-clamp-3 text-muted">
                    {/* web snippets are search summaries, not literal quotes */}
                    {s.kind === 'web' ? s.snippet : `“${s.snippet}”`}
                  </p>
                )}
              </div>
            </li>
          )
        })}
      </ol>
    </details>
  )
}
