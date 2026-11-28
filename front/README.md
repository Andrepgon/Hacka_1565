> **Chat do template:** compilado no Docker e servido pelo backend, mas nenhuma tela do produto o usa.

# Front do chat (template)

Chat em React 19 + Vite + TypeScript que fala o contrato SSE de `templates/CONTRATO.md`.
Mostra texto ao vivo, passos do agente, fontes citadas como `[n]`, cards/tabela/mapa vindos de ferramentas,
perguntas do agente, propostas com Confirmar/Cancelar, sugestões e custo do turno.

Estilo com Tailwind CSS v4 (`@tailwindcss/vite`) e tokens em variáveis CSS, com tema claro/escuro sem flash.
O mapa (MapLibre GL) só é baixado quando uma ferramenta manda pontos.

## Rodar

```bash
pnpm install
pnpm mock      # backend falso na porta 8000 (sem LLM, sem chave), opcional
pnpm dev       # http://localhost:5173 — /api e /health vão para http://localhost:8000
```

Com o backend real rodando na 8000, pule o `pnpm mock`.

O mock escolhe o cenário pela mensagem: `mapa` (cards + mapa), `pedido` (proposta → Confirmar/Cancelar),
`pergunta` (pergunta com opções), `erro` (evento `error`), `fora` (recusa). Qualquer outra coisa gera
uma resposta com duas fontes, tabela e sugestões. Serve para mexer na UI antes de o backend existir.

O mock é aproximado: usa ids de `step` próprios (`search`, `tool-geocode`, `draft`, `write`, em vez de
`scope`, `route`, `tool:<call_id>`, `answer`, `commit`), emite `error` com `reason: "model_error"` (fora do
vocabulário do [CONTRATO](../CONTRATO.md)) e aceita qualquer `action` sem 422. Para conferir o contrato,
rode o backend com `LLM_FAKE=1`.

| Comando | O que faz |
|---|---|
| `pnpm test --run` | testes (vitest + Testing Library), sem rede |
| `pnpm typecheck` | `tsc --noEmit` |
| `pnpm build` | typecheck + build em `dist/` (o backend serve essa pasta em `/`) |
| `pnpm preview` | serve o `dist/` localmente |

## Variáveis de ambiente

Só variáveis `VITE_*` chegam ao navegador e **ficam públicas no bundle**. Nunca coloque segredo aqui.
Crie `.env.local` a partir de `.env.example` se precisar.

| Variável | Uso | Padrão |
|---|---|---|
| `VITE_APP_NAME` | nome no cabeçalho e no título da aba | `Assistente` |
| `VITE_MAPTILER_API_KEY` | estilo de mapa do MapTiler (claro/escuro) | sem chave: estilo gratuito do OpenFreeMap |
| `VITE_API_URL` | origem do backend, se não for a mesma do front | vazio (mesma origem / proxy do Vite) |

No deploy (Docker), as `VITE_*` precisam existir **no estágio de build** do front, porque o Vite as embute no JS.
A chave do MapTiler no navegador é pública por natureza: restrinja por domínio no painel do MapTiler.

## Mapa do código

```
src/
  config.ts              nome do app, exemplos da tela inicial, URL da API, chave do mapa, limites
                         (MAX_SUGGESTIONS = 3, MAX_QUESTION_OPTIONS = 4)
  api/events.ts          união discriminada dos eventos + allowlist (KNOWN_EVENT_TYPES) + parseEvent
  api/sse.ts             readSSE(): gerador assíncrono sobre fetch + ReadableStream
  api/client.ts          streamTurn() ('ended' | 'dropped'), getChat(), getHealth(), ApiError, ButtonAction
  hooks/useChat.ts       applyEvent + chatReducer puros (eventos → mensagens) + hook useChat (send, stop, confirmProposal, cancelProposal, answerQuestion, reload, reset)
  components/
    Chat.tsx             tela: cabeçalho, lista que segue o fim, caixa de texto, tema
    MessageBubble.tsx    junta tudo de uma resposta do assistente
    Markdown.tsx         markdown seguro (sem HTML cru) com [n] ligado às fontes
    StepsTimeline.tsx    passos com merge por id; recolhe no fim do turno
    Sources.tsx          fontes numeradas; o clique no [n] rola até aqui
    ToolDisplay.tsx      cards / tabela / pontos de mapa (+ "dados brutos" para chaves novas)
    MapView.tsx          MapLibre (lazy), segue o tema
    AgentQuestion.tsx    pergunta do agente com opções e resposta livre
    ProposalBar.tsx      proposta com prazo, Confirmar/Cancelar
    Suggestions.tsx      próximos passos (só na última resposta)
    CostBadge.tsx        custo e tokens do turno
mock/server.mjs          backend falso para a UI (Node puro); aproximado, não segue o contrato à risca
```

## Comportamentos que importam

- **Allowlist de eventos:** tipo desconhecido ou JSON inválido é ignorado. O backend pode criar eventos novos sem quebrar o front.
- **Fim do turno:** `done` → `ended`. Se a conexão fecha antes, o turno fica `dropped`, sem retry automático, e aparece o botão "Recarregar conversa" (relê o histórico do servidor).
- **Idempotência:** cada envio leva um `client_message_id` (`crypto.randomUUID`, com fallback fora de HTTPS).
- **Ações forçadas:** Confirmar/Cancelar enviam um turno com `action: "confirm" | "cancel"` (tipo `ButtonAction`). São os únicos valores aceitos: o backend responde 422 para qualquer outro. O front nunca monta o dado final: só confirma o que o servidor propôs.
- **Limites:** no máximo 3 sugestões e 4 opções por pergunta (`MAX_SUGGESTIONS`, `MAX_QUESTION_OPTIONS` em `config.ts`), os mesmos do backend e dos canais. O corte acontece no `applyEvent` e de novo nos componentes.
- **Chat ocupado:** se o mesmo chat já tem um turno rodando, o stream traz `error` com `reason: "chat_busy"` e `done` (HTTP 200), e a mensagem aparece na bolha.
- **Citações:** `[n]` só vira link se a fonte `n` chegou no turno. Número sem fonte fica como texto (nada de citação fantasma).
- **Segurança do markdown:** `react-markdown` sem `rehype-raw` e com `skipHtml`; links só `http(s)`/`mailto`; imagens do texto do modelo não carregam.
- **Passos:** um passo que ficou `running` num turno encerrado aparece como "interrompido".
- **Histórico:** o `chat_id` fica no `localStorage`; ao abrir, o front chama `GET /api/chats/{id}`. "Nova conversa" esquece o id.

## Como acrescentar um tipo de evento

Exemplo: o backend passa a mandar `{"type": "progress", "percent": 40}`.

1. `src/api/events.ts`: crie `interface ProgressEvent extends Envelope { type: 'progress'; percent: number }`,
   inclua na união `ChatEvent` e em `KNOWN_EVENT_TYPES`. (Se esquecer a allowlist, o `tsc` acusa.)
2. `src/hooks/useChat.ts`: adicione o campo em `AssistantMessage` (ex.: `progress?: number`) e um `case 'progress'`
   em `applyEvent`. O `switch` é exaustivo: sem o `case`, o `tsc` falha.
3. Mostre o campo em `MessageBubble.tsx` (ou num componente novo).
4. Teste no `useChat.test.ts` com `ev('progress', { percent: 40 })`.
5. Atualize a tabela de eventos no `CONTRATO.md` e o `events.py` do backend.

## Como acrescentar um tipo de display de ferramenta

O `tool.display.display` é um objeto livre. Chaves conhecidas hoje: `title`, `cards`, `table`, `points`.
Chaves desconhecidas aparecem em "Dados brutos", então nada some.

1. Tipifique a chave em `DisplayPayload` (`src/api/events.ts`), por exemplo `chart?: { labels: string[]; values: number[] }`.
2. Em `ToolDisplay.tsx`, adicione a chave em `KNOWN_KEYS` e renderize (`{d.chart && <Chart data={d.chart} />}`).
3. Componente pesado? Carregue com `React.lazy`, como o `MapView`.
4. No backend, a ferramenta devolve `ToolResult(display={"chart": {...}})`.

Formatos aceitos hoje:

```json
{
  "title": "Pontos encontrados",
  "cards": [{ "title": "Item", "subtitle": "opcional", "body": "texto", "url": "https://…", "image": "https://…", "badges": ["tag"] }],
  "table": { "columns": ["Nome", "Prazo"], "rows": [["A", "2 dias"], { "Nome": "B", "Prazo": "5 dias" }] },
  "points": [{ "lat": -22.9, "lon": -43.2, "label": "Ponto A", "description": "texto do popup" }]
}
```

Textos de ferramenta são sempre renderizados como texto (nunca HTML), inclusive no popup do mapa.

## Personalizar rápido

- Cores e raio: tokens no topo de `src/index.css` (`--accent`, `--bg`…), nos dois temas.
- Nome: `VITE_APP_NAME`. Exemplos da tela inicial e texto de boas-vindas: `src/config.ts`.
- Centro padrão do mapa: `DEFAULT_CENTER` em `MapView.tsx`.
