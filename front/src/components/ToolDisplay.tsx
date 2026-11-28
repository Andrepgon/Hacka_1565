// Renders tool.display payloads: cards, table, map points. Unknown keys fall back to raw JSON.
// To add a new display kind: add a key to DisplayPayload (api/events.ts) and a renderer here.
import { lazy, Suspense, useMemo } from 'react'
import type { CardItem, DisplayPayload, MapPoint, TableData } from '../api/events'
import type { ToolDisplayItem } from '../hooks/useChat'

// MapLibre is heavy (~800 KB): load only when a display has points.
const MapView = lazy(() => import('./MapView'))

const KNOWN_KEYS = new Set(['title', 'cards', 'table', 'points'])

function safeUrl(url?: string): string | null {
  if (!url) return null
  try {
    const u = new URL(url, window.location.href)
    return u.protocol === 'http:' || u.protocol === 'https:' ? u.href : null
  } catch {
    return null
  }
}

function Cards({ cards }: { cards: CardItem[] }) {
  return (
    <div className="grid gap-2 sm:grid-cols-2">
      {cards.map((c, i) => {
        const href = safeUrl(c.url)
        const img = safeUrl(c.image)
        const inner = (
          <>
            {img && <img src={img} alt="" loading="lazy" className="mb-2 aspect-video w-full rounded-lg object-cover" />}
            <div className="font-medium">{c.title}</div>
            {c.subtitle && <div className="text-xs text-muted">{c.subtitle}</div>}
            {c.body && <p className="mt-1 line-clamp-4 text-sm text-muted">{c.body}</p>}
            {!!c.badges?.length && (
              <div className="mt-2 flex flex-wrap gap-1">
                {c.badges.map((b) => (
                  <span key={b} className="rounded-full bg-accent-soft px-2 py-0.5 text-xs text-accent">
                    {b}
                  </span>
                ))}
              </div>
            )}
          </>
        )
        const cls = 'block rounded-xl border border-border bg-surface p-3 text-sm'
        return href ? (
          <a key={i} href={href} target="_blank" rel="noopener noreferrer" className={`${cls} hover:border-accent`}>
            {inner}
          </a>
        ) : (
          <div key={i} className={cls}>
            {inner}
          </div>
        )
      })}
    </div>
  )
}

function cell(v: unknown): string {
  if (v == null) return '—'
  if (typeof v === 'number') return v.toLocaleString('pt-BR')
  if (typeof v === 'object') return JSON.stringify(v)
  return String(v)
}

function Table({ table }: { table: TableData }) {
  const columns = table.columns ?? []
  const rows = (table.rows ?? []).map((r) => (Array.isArray(r) ? r : columns.map((c) => r[c])))
  return (
    <div className="overflow-x-auto rounded-xl border border-border">
      <table className="w-full border-collapse text-sm">
        <thead className="bg-surface-2">
          <tr>
            {columns.map((c) => (
              <th key={c} className="px-3 py-2 text-left font-semibold whitespace-nowrap">
                {c}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i} className="border-t border-border">
              {r.map((v, j) => (
                <td key={j} className="px-3 py-1.5 align-top">
                  {cell(v)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export function validPoints(points: unknown): MapPoint[] {
  if (!Array.isArray(points)) return []
  return points.filter((p): p is MapPoint => {
    if (!p || typeof p !== 'object') return false
    const lon = (p as MapPoint).lon ?? (p as MapPoint).lng
    const lat = (p as MapPoint).lat
    return Number.isFinite(lat) && Number.isFinite(lon) && Math.abs(lat) <= 90 && Math.abs(lon!) <= 180
  })
}

function Extra({ display }: { display: DisplayPayload }) {
  const extra = Object.fromEntries(Object.entries(display).filter(([k]) => !KNOWN_KEYS.has(k)))
  if (!Object.keys(extra).length) return null
  return (
    <details className="text-xs text-muted">
      <summary className="cursor-pointer">Dados brutos</summary>
      <pre className="mt-1 max-h-60 overflow-auto rounded-lg bg-surface-2 p-2">{JSON.stringify(extra, null, 2)}</pre>
    </details>
  )
}

export function ToolDisplay({ item }: { item: ToolDisplayItem }) {
  const d = item.display ?? {}
  // Stable array: MapView rebuilds the map when `points` changes identity
  const points = useMemo(() => validPoints(d.points), [d.points])
  return (
    <section className="my-3 space-y-2" aria-label={d.title ?? `Resultado de ${item.tool}`}>
      {d.title && <h3 className="text-sm font-semibold">{d.title}</h3>}
      {Array.isArray(d.cards) && d.cards.length > 0 && <Cards cards={d.cards} />}
      {d.table && Array.isArray(d.table.columns) && <Table table={d.table} />}
      {points.length > 0 && (
        <Suspense
          fallback={<div className="h-64 animate-pulse rounded-xl border border-border bg-surface-2" aria-label="Carregando mapa" />}
        >
          <MapView points={points} />
        </Suspense>
      )}
      <Extra display={d} />
    </section>
  )
}
