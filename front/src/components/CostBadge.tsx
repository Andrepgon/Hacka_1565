// Selo com o custo do turno (do evento `cost`): valor em US$ e total de tokens.
import type { Cost } from '../hooks/useChat'

const usd = new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'USD', maximumFractionDigits: 4 })
const int = new Intl.NumberFormat('pt-BR')

/** Formata o custo como "US$ 0,0025 · 1.020 tokens" (até 4 casas decimais; tokens de entrada + saída). */
export function formatCost(cost: Cost): string {
  const tokens = cost.tokensIn + cost.tokensOut
  return `${usd.format(cost.usdMicros / 1_000_000)} · ${int.format(tokens)} tokens`
}

/** Selo com o custo formatado; a dica ao passar o mouse separa tokens de entrada e de saída. */
export function CostBadge({ cost }: { cost: Cost }) {
  return (
    <span
      className="inline-flex items-center rounded-full bg-surface-2 px-2 py-0.5 text-[11px] text-muted tabular-nums"
      title={`Entrada: ${int.format(cost.tokensIn)} · Saída: ${int.format(cost.tokensOut)} tokens`}
    >
      {formatCost(cost)}
    </span>
  )
}
