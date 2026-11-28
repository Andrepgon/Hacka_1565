// Markdown seguro para o texto do agente: sem HTML cru, links só http(s) e mailto, sem imagens.
// Uma citação [n] só vira botão quando n é uma fonte recebida neste turno (nada de citação fantasma).
import { memo, useMemo } from 'react'
import ReactMarkdown, { type Components, type Options } from 'react-markdown'
import remarkGfm from 'remark-gfm'
import type { Parent, PhrasingContent, Root, Text } from 'mdast'

const CITE_RE = /\[(\d{1,3})\]/g
const SKIP_PARENTS = new Set(['link', 'linkReference', 'inlineCode', 'code'])

/**
 * Plugin do remark que quebra os nós de texto em [n] e troca cada citação válida por um nó de link.
 * Não entra em links nem em código.
 * @param options.valid Números das fontes que existem neste turno.
 */
function remarkCitations(options: { valid: Set<number> }) {
  const { valid } = options
  return (tree: Root) => {
    /** Percorre a árvore e substitui os filhos de texto que tinham citação válida. */
    const walk = (node: Parent) => {
      if (SKIP_PARENTS.has(node.type)) return
      const out: Parent['children'] = []
      let changed = false
      for (const child of node.children) {
        if (child.type === 'text') {
          const parts = splitCitations(child, valid)
          if (parts) {
            out.push(...parts)
            changed = true
            continue
          }
        } else if ('children' in child) {
          walk(child as Parent)
        }
        out.push(child)
      }
      if (changed) node.children = out
    }
    walk(tree)
  }
}

/**
 * Quebra um nó de texto nas citações [n] (até 3 dígitos) cujo número está em `valid`.
 * @returns Os pedaços de texto e os links `#cite-<n>` na ordem, ou `null` se não houver citação válida.
 */
function splitCitations(node: Text, valid: Set<number>): PhrasingContent[] | null {
  const value = node.value
  const parts: PhrasingContent[] = []
  let last = 0
  CITE_RE.lastIndex = 0
  for (let m = CITE_RE.exec(value); m; m = CITE_RE.exec(value)) {
    const n = Number(m[1])
    if (!valid.has(n)) continue
    if (m.index > last) parts.push({ type: 'text', value: value.slice(last, m.index) })
    parts.push({
      type: 'link',
      url: `#cite-${n}`,
      children: [{ type: 'text', value: String(n) }],
      data: { hProperties: { dataCite: String(n) } },
    })
    last = m.index + m[0].length
  }
  if (!parts.length) return null
  if (last < value.length) parts.push({ type: 'text', value: value.slice(last) })
  return parts
}

/**
 * Filtra o destino de um link: âncoras `#` passam como estão; o resto é resolvido em relação à página.
 * @returns A URL, se o protocolo for http, https ou mailto; `undefined` nos outros casos.
 */
function safeHref(href: string | undefined): string | undefined {
  if (!href) return undefined
  if (href.startsWith('#')) return href
  try {
    const u = new URL(href, window.location.href)
    return ['http:', 'https:', 'mailto:'].includes(u.protocol) ? u.href : undefined
  } catch {
    return undefined
  }
}

interface MarkdownProps {
  text: string
  sourceNumbers: number[]
  onCite?: (n: number) => void
}

/**
 * Desenha o markdown do agente com as citações ligadas às fontes.
 * @param sourceNumbers Números das fontes recebidas; só eles viram citação clicável.
 * @param onCite Chamada com o número da fonte quando o usuário clica numa citação.
 */
export const Markdown = memo(function Markdown({ text, sourceNumbers, onCite }: MarkdownProps) {
  const key = sourceNumbers.join(',')
  const remarkPlugins = useMemo<Options['remarkPlugins']>(
    () => [remarkGfm, [remarkCitations, { valid: new Set(key ? key.split(',').map(Number) : []) }]],
    [key],
  )

  const components = useMemo<Components>(
    () => ({
      /** Link: citação vira botão de fonte; link seguro abre em outra aba; link inseguro vira texto puro. */
      a({ node, href, children, ...rest }) {
        const props = node?.properties ?? {}
        const cite = props.dataCite ?? props['data-cite']
        if (cite != null) {
          const n = Number(cite)
          return (
            <a
              href={`#cite-${n}`}
              className="cite"
              aria-label={`Fonte ${n}`}
              onClick={(e) => {
                e.preventDefault()
                onCite?.(n)
              }}
            >
              {n}
            </a>
          )
        }
        const safe = safeHref(href)
        if (!safe) return <span>{children}</span>
        return (
          <a {...rest} href={safe} target="_blank" rel="noopener noreferrer">
            {children}
          </a>
        )
      },
      /** Imagem: mostra só o texto alternativo, ou nada sem ele. */
      img({ alt }) {
        // Nada de imagem remota vinda do texto do modelo (risco de rastreio e de quebrar o layout): mostra o texto alternativo.
        return alt ? <span className="text-muted">[imagem: {alt}]</span> : null
      },
    }),
    [onCite],
  )

  return (
    <ReactMarkdown
      remarkPlugins={remarkPlugins}
      components={components}
      skipHtml
    >
      {text}
    </ReactMarkdown>
  )
})
