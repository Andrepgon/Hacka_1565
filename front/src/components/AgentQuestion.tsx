// The agent asks the user something. Answering sends a normal turn with the answer as text.
import { useState } from 'react'
import { MAX_QUESTION_OPTIONS } from '../config'
import type { Question } from '../hooks/useChat'

interface Props {
  question: Question
  disabled: boolean
  onAnswer: (answer: string) => void
}

const MAX_ANSWER = 2000

export function AgentQuestion({ question, disabled, onAnswer }: Props) {
  const [text, setText] = useState('')
  const closed = question.answered || disabled
  const options = question.options.slice(0, MAX_QUESTION_OPTIONS)

  return (
    <div
      className={`my-3 rounded-xl border p-3 text-sm ${question.answered ? 'border-border opacity-70' : 'border-accent bg-accent-soft/40'}`}
      data-question-status={question.answered ? 'answered' : 'pending'}
    >
      <div className="mb-2 flex items-start gap-2">
        <span aria-hidden className="text-accent">?</span>
        <p className="font-medium">{question.text}</p>
      </div>
      {!question.answered && (
        <>
          {options.length > 0 && (
            <div className="flex flex-wrap gap-2">
              {options.map((opt) => (
                <button
                  key={opt}
                  type="button"
                  disabled={closed}
                  onClick={() => onAnswer(opt)}
                  className="rounded-full border border-accent bg-surface px-3 py-1.5 text-accent hover:bg-accent hover:text-accent-fg disabled:opacity-50"
                >
                  {opt}
                </button>
              ))}
            </div>
          )}
          <form
            className="mt-2 flex gap-2"
            onSubmit={(e) => {
              e.preventDefault()
              if (text.trim()) onAnswer(text.trim())
            }}
          >
            <input
              value={text}
              onChange={(e) => setText(e.target.value.slice(0, MAX_ANSWER))}
              disabled={closed}
              placeholder={options.length ? 'Ou escreva outra resposta' : 'Sua resposta'}
              aria-label="Resposta à pergunta do assistente"
              className="min-w-0 flex-1 rounded-lg border border-border bg-surface px-3 py-1.5 outline-none focus:border-accent"
            />
            <button
              type="submit"
              disabled={closed || !text.trim()}
              className="rounded-lg bg-accent px-3 py-1.5 font-medium text-accent-fg disabled:opacity-50"
            >
              Responder
            </button>
          </form>
        </>
      )}
      {question.answered && <p className="text-xs text-muted">Respondida</p>}
    </div>
  )
}
