// Turn cost (from the `cost` event). Useful in the demo to show the product is cheap.
import type { Cost } from '../hooks/useChat'

const usd = new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'USD', maximumFractionDigits: 4 })
const int = new Intl.NumberFormat('pt-BR')

export function formatCost(cost: Cost): string {
  const tokens = cost.tokensIn + cost.tokensOut
  return `${usd.format(cost.usdMicros / 1_000_000)} · ${int.format(tokens)} tokens`
}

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
