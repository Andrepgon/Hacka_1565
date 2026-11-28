// Agent steps, merged by id. Open while live; collapses into a summary button when the turn ends.
import { useState } from 'react'
import type { Step } from '../hooks/useChat'

type Visual = Step['status'] | 'stopped'

function StepIcon({ status }: { status: Visual }) {
  const base = 'mt-0.5 inline-flex size-4 shrink-0 items-center justify-center rounded-full text-[10px] font-bold'
  switch (status) {
    case 'running':
      return <span className={`${base} border-2 border-accent border-t-transparent motion-safe:animate-spin`} />
    case 'done':
      return <span className={`${base} bg-success text-bg`}>✓</span>
    case 'skipped':
      return <span className={`${base} border border-border text-muted`}>–</span>
    case 'error':
      return <span className={`${base} bg-danger text-bg`}>!</span>
    case 'stopped':
      return <span className={`${base} border border-warning text-warning`}>■</span>
  }
}

const STATUS_TEXT: Record<Visual, string> = {
  running: 'em andamento',
  done: 'concluído',
  skipped: 'pulado',
  error: 'com erro',
  stopped: 'interrompido',
}

export function StepsTimeline({ steps, live }: { steps: Step[]; live: boolean }) {
  const [open, setOpen] = useState(false)
  if (!steps.length) return null

  // "stopped" is derived: a step still running in a finished turn.
  const visual = (s: Step): Visual => (!live && s.status === 'running' ? 'stopped' : s.status)
  const current = [...steps].reverse().find((s) => s.status === 'running')
  const expanded = live || open

  return (
    <div className="mb-2 text-sm">
      {live ? (
        <div className="flex items-center gap-2 text-muted" aria-live="polite">
          <span className={current ? 'shimmer font-medium' : 'font-medium'}>
            {current ? current.label : 'Trabalhando…'}
          </span>
        </div>
      ) : (
        <button
          type="button"
          onClick={() => setOpen((v) => !v)}
          aria-expanded={open}
          className="inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 -ml-2 text-muted hover:bg-surface-2 hover:text-fg"
        >
          <span aria-hidden className={`transition-transform ${open ? 'rotate-90' : ''}`}>›</span>
          Passos do agente · {steps.length} {steps.length === 1 ? 'passo' : 'passos'}
        </button>
      )}
      {expanded && (
        <ol className="mt-2 space-y-1.5 border-l border-border pl-3">
          {steps.map((s) => {
            const v = visual(s)
            return (
              <li key={s.id} className="flex items-start gap-2">
                <StepIcon status={v} />
                <span className={v === 'skipped' ? 'text-muted line-through' : v === 'error' ? 'text-danger' : ''}>
                  {s.label}
                  <span className="sr-only"> ({STATUS_TEXT[v]})</span>
                  {v === 'stopped' && <span className="ml-1 text-xs text-warning">interrompido</span>}
                </span>
              </li>
            )
          })}
        </ol>
      )}
    </div>
  )
}
