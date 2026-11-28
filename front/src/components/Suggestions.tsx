// Botões de próximos passos. Aparecem só na última resposta; o clique envia o texto como mensagem do usuário.
import { MAX_SUGGESTIONS } from '../config'

interface Props {
  items: string[]
  disabled: boolean
  onPick: (text: string) => void
}

/** Desenha até MAX_SUGGESTIONS botões; não desenha nada sem sugestões. */
export function Suggestions({ items, disabled, onPick }: Props) {
  if (!items.length) return null
  return (
    <div className="mt-3 flex flex-wrap gap-2" aria-label="Sugestões">
      {items.slice(0, MAX_SUGGESTIONS).map((s) => (
        <button
          key={s}
          type="button"
          disabled={disabled}
          onClick={() => onPick(s)}
          className="rounded-full border border-border bg-surface px-3 py-1.5 text-left text-sm hover:border-accent hover:text-accent disabled:opacity-50"
        >
          {s}
        </button>
      ))}
    </div>
  )
}
