// Action that needs confirmation. Buttons send a turn with a forced action (confirm/cancel):
// the server built the proposal, the client only confirms it.
import { useEffect, useState } from 'react'
import type { Proposal } from '../hooks/useChat'

interface Props {
  proposal: Proposal
  disabled: boolean
  onConfirm: () => void
  onCancel: () => void
}

function remainingMs(expiresAt: string, now: number): number | null {
  const t = Date.parse(expiresAt)
  return Number.isFinite(t) ? t - now : null
}

function fmt(ms: number) {
  const s = Math.max(0, Math.ceil(ms / 1000))
  const m = Math.floor(s / 60)
  return m > 0 ? `${m} min ${String(s % 60).padStart(2, '0')} s` : `${s} s`
}

export function ProposalBar({ proposal, disabled, onConfirm, onCancel }: Props) {
  const [now, setNow] = useState(() => Date.now())
  const pending = proposal.state === 'pending'

  useEffect(() => {
    if (!pending) return
    const t = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(t)
  }, [pending])

  const left = remainingMs(proposal.expiresAt, now)
  const expired = left !== null && left <= 0

  return (
    <div className="my-3 rounded-xl border border-warning bg-warning-soft p-3 text-sm" role="group" aria-label="Confirmação necessária">
      <div className="mb-1 text-xs font-semibold tracking-wide text-warning uppercase">Confirmação necessária</div>
      <p className="whitespace-pre-wrap">{proposal.summary}</p>
      {pending && !expired && (
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={onConfirm}
            disabled={disabled}
            className="rounded-lg bg-accent px-4 py-2 font-medium text-accent-fg disabled:opacity-50"
          >
            Confirmar
          </button>
          <button
            type="button"
            onClick={onCancel}
            disabled={disabled}
            className="rounded-lg border border-border bg-surface px-4 py-2 disabled:opacity-50"
          >
            Cancelar
          </button>
          {left !== null && <span className="text-xs text-muted">expira em {fmt(left)}</span>}
        </div>
      )}
      {pending && expired && <p className="mt-2 text-xs text-muted">Proposta expirada. Peça de novo se ainda quiser.</p>}
      {proposal.state === 'confirmed' && <p className="mt-2 text-xs text-success">Confirmado</p>}
      {proposal.state === 'cancelled' && <p className="mt-2 text-xs text-muted">Cancelado</p>}
    </div>
  )
}
