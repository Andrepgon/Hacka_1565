// Tela inteira do chat do template: cabeçalho com troca de tema, lista de mensagens (que acompanha o
// fim enquanto a resposta chega) e caixa de texto.
import { useEffect, useLayoutEffect, useRef, useState, type FormEvent, type KeyboardEvent } from 'react'
import { APP_NAME, EXAMPLE_PROMPTS, WELCOME_TEXT } from '../config'
import { useChat } from '../hooks/useChat'
import { MessageBubble } from './MessageBubble'

type Theme = 'light' | 'dark'

/**
 * Lê o tema atual de `data-theme` no elemento raiz.
 * @returns O tema e a função que alterna entre claro e escuro, gravando a escolha no localStorage.
 */
function useTheme(): [Theme, () => void] {
  const [theme, setTheme] = useState<Theme>(() =>
    document.documentElement.dataset.theme === 'dark' ? 'dark' : 'light',
  )
  /** Troca o tema no elemento raiz e grava a escolha em `theme` no localStorage. */
  const toggle = () => {
    const next: Theme = theme === 'dark' ? 'light' : 'dark'
    document.documentElement.dataset.theme = next
    try {
      localStorage.setItem('theme', next)
    } catch {
      // armazenamento bloqueado: o tema vale só enquanto a página estiver aberta
    }
    setTheme(next)
  }
  return [theme, toggle]
}

/**
 * Tela do chat.
 * @param restore Quando verdadeiro (padrão), restaura do servidor a última conversa guardada; os testes passam `false`.
 */
export function Chat({ restore = true }: { restore?: boolean }) {
  const chat = useChat({ restore })
  const { state } = chat
  const [draft, setDraft] = useState('')
  const [theme, toggleTheme] = useTheme()
  const scrollRef = useRef<HTMLDivElement>(null)
  const stickRef = useRef(true)
  const inputRef = useRef<HTMLTextAreaElement>(null)

  /** Acompanha o fim da lista só se o usuário já estava a menos de 80 px dele. */
  const onScroll = () => {
    const el = scrollRef.current
    if (el) stickRef.current = el.scrollHeight - el.scrollTop - el.clientHeight < 80
  }
  useLayoutEffect(() => {
    const el = scrollRef.current
    if (el && stickRef.current) el.scrollTop = el.scrollHeight
  }, [state.messages])

  useEffect(() => {
    if (!state.busy) inputRef.current?.focus({ preventScroll: true })
  }, [state.busy])

  /** Envia o texto, limpa a caixa e volta a acompanhar o fim; ignora texto vazio ou turno rodando. */
  const submit = (text: string) => {
    if (!text.trim() || state.busy) return
    stickRef.current = true
    setDraft('')
    void chat.send(text)
  }

  /** Embrulha uma ação que começa turno para que a lista role até a resposta nova. */
  const follow =
    <A extends unknown[]>(fn: (...args: A) => unknown) =>
    (...args: A) => {
      stickRef.current = true
      void fn(...args)
    }

  /** Envia o rascunho ao submeter o formulário. */
  const onSubmit = (e: FormEvent) => {
    e.preventDefault()
    submit(draft)
  }

  /** Enter envia; Shift+Enter quebra a linha; durante a composição por IME (editor de método de entrada) o Enter não envia. */
  const onKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault()
      submit(draft)
    }
  }

  const empty = state.messages.length === 0
  const lastIndex = state.messages.length - 1

  return (
    <div className="flex h-dvh flex-col bg-bg text-fg">
      <header className="sticky top-0 z-10 border-b border-border bg-bg/85 backdrop-blur">
        <div className="mx-auto flex max-w-3xl items-center gap-2 px-4 py-3">
          <div aria-hidden className="flex size-8 items-center justify-center rounded-lg bg-accent text-sm font-bold text-accent-fg">
            {APP_NAME.slice(0, 1).toUpperCase()}
          </div>
          <h1 className="flex-1 truncate text-base font-semibold">{APP_NAME}</h1>
          {!empty && (
            <button
              type="button"
              onClick={() => {
                chat.reset()
                setDraft('')
              }}
              className="rounded-lg px-2.5 py-1.5 text-sm text-muted hover:bg-surface-2 hover:text-fg"
            >
              Nova conversa
            </button>
          )}
          <button
            type="button"
            onClick={toggleTheme}
            aria-label={theme === 'dark' ? 'Usar tema claro' : 'Usar tema escuro'}
            className="flex size-9 items-center justify-center rounded-lg text-muted hover:bg-surface-2 hover:text-fg"
          >
            {theme === 'dark' ? '☀' : '☾'}
          </button>
        </div>
      </header>

      <div ref={scrollRef} onScroll={onScroll} className="flex-1 overflow-y-auto">
        <main className="mx-auto flex max-w-3xl flex-col gap-6 px-4 py-6">
          {empty ? (
            <div className="mt-[12vh] text-center">
              <h2 className="text-2xl font-semibold">Olá! Como posso ajudar?</h2>
              <p className="mx-auto mt-2 max-w-md text-muted">{WELCOME_TEXT}</p>
              <div className="mt-6 flex flex-col items-stretch gap-2 sm:flex-row sm:flex-wrap sm:justify-center">
                {EXAMPLE_PROMPTS.map((p) => (
                  <button
                    key={p}
                    type="button"
                    onClick={() => submit(p)}
                    className="rounded-xl border border-border bg-surface px-4 py-2.5 text-sm shadow-card hover:border-accent"
                  >
                    {p}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            state.messages.map((m, i) => (
              <MessageBubble
                key={m.id}
                message={m}
                isLast={i === lastIndex}
                busy={state.busy}
                onSend={submit}
                onConfirm={follow(chat.confirmProposal)}
                onCancel={follow(chat.cancelProposal)}
                onAnswer={follow(chat.answerQuestion)}
                onReload={chat.reload}
              />
            ))
          )}
        </main>
      </div>

      <footer className="border-t border-border bg-bg pb-[env(safe-area-inset-bottom)]">
        <form onSubmit={onSubmit} className="mx-auto flex max-w-3xl items-end gap-2 px-4 py-3">
          <label htmlFor="composer" className="sr-only">
            Mensagem
          </label>
          <textarea
            id="composer"
            ref={inputRef}
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={onKeyDown}
            rows={1}
            placeholder="Escreva sua mensagem…"
            className="max-h-40 min-h-11 flex-1 resize-none rounded-xl border border-border bg-surface px-4 py-2.5 text-base outline-none field-sizing-content focus:border-accent"
          />
          {state.busy ? (
            <button
              type="button"
              onClick={chat.stop}
              className="h-11 rounded-xl border border-border bg-surface px-4 text-sm font-medium hover:border-danger hover:text-danger"
            >
              Parar
            </button>
          ) : (
            <button
              type="submit"
              disabled={!draft.trim()}
              className="h-11 rounded-xl bg-accent px-4 text-sm font-medium text-accent-fg disabled:opacity-40"
            >
              Enviar
            </button>
          )}
        </form>
      </footer>
    </div>
  )
}
