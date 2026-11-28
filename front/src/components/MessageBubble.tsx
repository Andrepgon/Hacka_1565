// Uma mensagem do chat. A bolha do agente empilha, nesta ordem: passos, texto com [n], displays das
// ferramentas, fontes, perguntas, proposta, recusa ou erro, aviso de conexão caída, sugestões e custo.
import { useCallback, useMemo } from 'react'
import type { AssistantMessage, ChatMessage } from '../hooks/useChat'
import { AgentQuestion } from './AgentQuestion'
import { CostBadge } from './CostBadge'
import { Markdown } from './Markdown'
import { ProposalBar } from './ProposalBar'
import { Sources, sourceAnchorId } from './Sources'
import { StepsTimeline } from './StepsTimeline'
import { Suggestions } from './Suggestions'
import { ToolDisplay } from './ToolDisplay'

/** Ações que a tela do chat passa para cada bolha; `busy` diz se há turno rodando. */
export interface MessageActions {
  busy: boolean
  onSend: (text: string) => void
  onConfirm: (messageId: string, proposalId: string) => void
  onCancel: (messageId: string, proposalId: string) => void
  onAnswer: (messageId: string, questionId: string, answer: string) => void
  onReload: () => void
}

interface Props extends MessageActions {
  message: ChatMessage
  isLast: boolean
}

/**
 * Desenha uma mensagem: a do usuário como bolha simples à direita, a do agente com AssistantBubble.
 * @param isLast Se é a última mensagem; só ela mostra sugestões e deixa a proposta clicável.
 */
export function MessageBubble({ message, isLast, ...actions }: Props) {
  if (message.role === 'user') {
    return (
      <div className="flex justify-end">
        <div className="max-w-[85%] rounded-2xl rounded-br-md bg-accent px-4 py-2.5 whitespace-pre-wrap text-accent-fg shadow-card">
          {message.text}
        </div>
      </div>
    )
  }
  return <AssistantBubble message={message} isLast={isLast} {...actions} />
}

/**
 * Desenha a resposta do agente com todas as partes que chegaram até agora.
 * Mostra "Pensando…" enquanto o turno roda sem texto nem passos; sugestões e custo só aparecem depois do fim.
 */
function AssistantBubble({
  message: m,
  isLast,
  busy,
  onSend,
  onConfirm,
  onCancel,
  onAnswer,
  onReload,
}: Props & { message: AssistantMessage }) {
  const live = m.status === 'streaming'
  const sourceNumbers = useMemo(() => m.sources.map((s) => s.n), [m.sources])

  /** Ao clicar em [n]: abre a lista de fontes, rola até a fonte `n` e a faz piscar. */
  const onCite = useCallback(
    (n: number) => {
      const el = document.getElementById(sourceAnchorId(m.id, n))
      if (!el) return
      const details = el.closest('details')
      if (details) details.open = true
      el.scrollIntoView?.({ behavior: 'smooth', block: 'nearest' })
      el.classList.remove('source-flash')
      void el.offsetWidth // restart animation
      el.classList.add('source-flash')
    },
    [m.id],
  )

  const waiting = live && !m.text && !m.steps.length

  return (
    <article className="flex gap-3" aria-busy={live}>
      <div aria-hidden className="mt-1 hidden size-7 shrink-0 items-center justify-center rounded-full bg-accent-soft text-xs font-bold text-accent sm:flex">
        IA
      </div>
      <div className="min-w-0 flex-1">
        <StepsTimeline steps={m.steps} live={live} />

        {waiting && <div className="shimmer text-sm">Pensando…</div>}

        {m.text && (
          <div className={`prose-chat ${live ? 'typing-caret' : ''}`}>
            <Markdown text={m.text} sourceNumbers={sourceNumbers} onCite={onCite} />
          </div>
        )}

        {m.displays.map((d, i) => (
          <ToolDisplay key={i} item={d} />
        ))}

        <Sources messageId={m.id} sources={m.sources} />

        {m.questions.map((q) => (
          <AgentQuestion
            key={q.id}
            question={q}
            disabled={busy}
            onAnswer={(answer) => onAnswer(m.id, q.id, answer)}
          />
        ))}

        {m.proposal && (
          <ProposalBar
            proposal={m.proposal}
            disabled={busy || !isLast}
            onConfirm={() => onConfirm(m.id, m.proposal!.id)}
            onCancel={() => onCancel(m.id, m.proposal!.id)}
          />
        )}

        {m.refusal && (
          <div role="status" className="my-2 rounded-xl border border-warning bg-warning-soft p-3 text-sm">
            {m.refusal.message || 'Não posso ajudar com isso aqui.'}
          </div>
        )}

        {m.error && (
          <div role="alert" className="my-2 rounded-xl border border-danger bg-danger-soft p-3 text-sm">
            <p>{m.error.message || 'Algo deu errado.'}</p>
            {m.error.ref && <p className="mt-1 text-xs text-muted">Código para suporte: {m.error.ref}</p>}
          </div>
        )}

        {m.status === 'dropped' && (
          <div role="alert" className="my-2 flex flex-wrap items-center gap-2 rounded-xl border border-warning bg-warning-soft p-3 text-sm">
            <span>A conexão caiu antes do fim da resposta.</span>
            <button type="button" onClick={onReload} className="rounded-lg border border-border bg-surface px-2 py-1 text-xs">
              Recarregar conversa
            </button>
          </div>
        )}

        {m.status === 'stopped' && <p className="mt-1 text-xs text-muted">Resposta interrompida.</p>}

        {isLast && !live && <Suggestions items={m.suggestions} disabled={busy} onPick={onSend} />}

        {m.cost && !live && (
          <div className="mt-2">
            <CostBadge cost={m.cost} />
          </div>
        )}
      </div>
    </article>
  )
}
