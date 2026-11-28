// Safe markdown: no raw HTML, only http(s)/mailto links, [n] citations become chips
// only when n is a source received in this turn (no phantom citations).
import { memo, useMemo } from 'react'
import ReactMarkdown, { type Components, type Options } from 'react-markdown'
import remarkGfm from 'remark-gfm'
import type { Parent, PhrasingContent, Root, Text } from 'mdast'

const CITE_RE = /\[(\d{1,3})\]/g
const SKIP_PARENTS = new Set(['link', 'linkReference', 'inlineCode', 'code'])

/** remark plugin: split text nodes on [n] into citation link nodes. */
function remarkCitations(options: { valid: Set<number> }) {
  const { valid } = options
  return (tree: Root) => {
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

export const Markdown = memo(function Markdown({ text, sourceNumbers, onCite }: MarkdownProps) {
  const key = sourceNumbers.join(',')
  const remarkPlugins = useMemo<Options['remarkPlugins']>(
    () => [remarkGfm, [remarkCitations, { valid: new Set(key ? key.split(',').map(Number) : []) }]],
    [key],
  )

  const components = useMemo<Components>(
    () => ({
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
      img({ alt }) {
        // No remote images from model text (tracking / layout risk): show alt text.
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
