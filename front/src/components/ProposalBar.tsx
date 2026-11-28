// Ação que precisa de confirmação. Os botões enviam um turno com ação forçada (confirm ou cancel):
// quem monta a proposta é o servidor; o cliente só confirma ou cancela.
import { useEffect, useState } from 'react'
import type { Proposal } from '../hooks/useChat'

interface Props {
  proposal: Proposal
  disabled: boolean
  onConfirm: () => void
  onCancel: () => void
}

/**
 * Calcula quanto falta para a proposta vencer.
 * @param expiresAt Data e hora ISO 8601 do vencimento.
 * @param now Instante atual em milissegundos desde 1970.
 * @returns Os milissegundos restantes (negativo depois do vencimento), ou `null` se a data não puder ser lida.
 */
function remainingMs(expiresAt: string, now: number): number | null {
  const t = Date.parse(expiresAt)
  return Number.isFinite(t) ? t - now : null
}

/** Formata milissegundos como "M min SS s" ou, abaixo de um minuto, "S s" (arredonda para cima, nunca negativo). */
function fmt(ms: number) {
  const s = Math.max(0, Math.ceil(ms / 1000))
  const m = Math.floor(s / 60)
  return m > 0 ? `${m} min ${String(s % 60).padStart(2, '0')} s` : `${s} s`
}

/**
 * Mostra o resumo da proposta e, enquanto ela está pendente e no prazo, os botões Confirmar e
 * Cancelar com a contagem regressiva (atualizada a cada segundo). Vencida, avisa que expirou.
 * @param disabled Trava os botões (turno rodando ou mensagem que não é a última).
 */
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
