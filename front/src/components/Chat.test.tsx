import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Chat } from './Chat'
import { ev, resetSeq, sseBody, streamOf } from '../test/sse-helpers'

function sseResponse(events: Array<Record<string, unknown>>) {
  return new Response(streamOf(sseBody(events), 9), {
    status: 200,
    headers: { 'Content-Type': 'text/event-stream' },
  })
}

describe('<Chat />', () => {
  const fetchMock = vi.fn()

  beforeEach(() => {
    resetSeq()
    fetchMock.mockReset()
    vi.stubGlobal('fetch', fetchMock)
  })
  afterEach(() => vi.unstubAllGlobals())

  it('sends a message and renders the streamed answer with citation, source, suggestion and cost', async () => {
    fetchMock.mockResolvedValueOnce(
      sseResponse([
        ev('turn.start', { chat_id: 'chat-1' }),
        ev('step', { id: 'search', label: 'Buscando nos documentos', status: 'running' }),
        ev('source', { n: 1, title: 'Guia de serviços', snippet: 'O prazo é de 30 dias.', kind: 'doc' }),
        ev('step', { id: 'search', label: 'Buscando nos documentos', status: 'done' }),
        ev('text.delta', { text: 'O prazo é de **30 dias** [1]. Ver também [7].' }),
        ev('future.event', { anything: true }), // unknown: ignored
        ev('suggestions', { items: ['Como abrir o pedido?'] }),
        ev('cost', { usd_micros: 2500, tokens_in: 900, tokens_out: 120 }),
        ev('done'),
      ]),
    )
    const user = userEvent.setup()
    render(<Chat restore={false} />)

    await user.type(screen.getByLabelText('Mensagem'), 'Qual o prazo?{Enter}')

    expect(await screen.findByText('30 dias')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Fonte 1' })).toHaveClass('cite')
    expect(screen.queryByRole('link', { name: 'Fonte 7' })).toBeNull() // no phantom citation
    expect(screen.getByText('Guia de serviços')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Passos do agente · 1 passo/ })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Como abrir o pedido?' })).toBeInTheDocument()
    expect(screen.getByText(/1\.020 tokens/)).toBeInTheDocument()

    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe('/api/chat')
    const body = JSON.parse(init.body)
    expect(body).toMatchObject({ message: 'Qual o prazo?', chat_id: null })
    expect(body.client_message_id).toMatch(/^[0-9a-f-]{36}$/)
  })

  it('confirms a proposal by sending the forced action', async () => {
    fetchMock
      .mockResolvedValueOnce(
        sseResponse([
          ev('turn.start', { chat_id: 'chat-2' }),
          ev('text.delta', { text: 'Posso abrir o pedido.' }),
          ev('proposal', { id: 'p1', summary: 'Abrir pedido de serviço', expires_at: '2099-01-01T00:00:00Z' }),
          ev('done'),
        ]),
      )
      .mockResolvedValueOnce(
        sseResponse([ev('turn.start', { chat_id: 'chat-2' }), ev('text.delta', { text: 'Pedido aberto.' }), ev('done')]),
      )
    const user = userEvent.setup()
    render(<Chat restore={false} />)

    await user.type(screen.getByLabelText('Mensagem'), 'Abra um pedido{Enter}')
    await user.click(await screen.findByRole('button', { name: 'Confirmar' }))

    expect(await screen.findByText('Pedido aberto.')).toBeInTheDocument()
    expect(screen.getByText('Confirmado')).toBeInTheDocument()
    const body = JSON.parse(fetchMock.mock.calls[1][1].body)
    expect(body).toMatchObject({ action: 'confirm', chat_id: 'chat-2' })
  })

  it('shows an error from the stream and an error before the stream', async () => {
    fetchMock
      .mockResolvedValueOnce(
        sseResponse([
          ev('turn.start', { chat_id: 'c' }),
          ev('error', { reason: 'model_error', message: 'O modelo falhou.', ref: 'r-42' }),
          ev('done'),
        ]),
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ detail: { reason: 'rate_limited', message: 'Calma aí.' } }), {
          status: 429,
          headers: { 'Content-Type': 'application/json' },
        }),
      )
    const user = userEvent.setup()
    render(<Chat restore={false} />)

    await user.type(screen.getByLabelText('Mensagem'), 'a{Enter}')
    expect(await screen.findByText('O modelo falhou.')).toBeInTheDocument()
    expect(screen.getByText(/r-42/)).toBeInTheDocument()

    await waitFor(() => expect(screen.getByLabelText('Mensagem')).not.toBeDisabled())
    await user.type(screen.getByLabelText('Mensagem'), 'b{Enter}')
    expect(await screen.findByText('Calma aí.')).toBeInTheDocument()
  })
})
