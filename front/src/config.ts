// Configuração do chat do template no navegador. Só as variáveis VITE_* chegam ao navegador:
// nunca ponha segredo aqui.

const env = import.meta.env

// Nome no cabeçalho e no título da aba; sem VITE_APP_NAME, fica "Assistente".
export const APP_NAME: string = env.VITE_APP_NAME?.trim() || 'Assistente'

// Vazio = mesma origem (o proxy do Vite em desenvolvimento, ou o backend servindo dist/). A barra final é removida.
export const API_URL: string = (env.VITE_API_URL?.trim() || '').replace(/\/+$/, '')

// Chave do MapTiler para o estilo do mapa. Vazia, o mapa usa o OpenFreeMap (ver MapView.tsx).
export const MAPTILER_API_KEY: string = env.VITE_MAPTILER_API_KEY?.trim() || ''

// Os mesmos limites do backend (MAX_SUGGESTIONS e MAX_OPTIONS em backend/app/agent/router.py), segundo
// docs/CONTRATO.md. Sugestões e opções além disso são cortadas.
export const MAX_SUGGESTIONS = 3
export const MAX_QUESTION_OPTIONS = 4

// Botões de exemplo da tela vazia. São os textos genéricos do template.
export const EXAMPLE_PROMPTS: string[] = [
  'O que você consegue fazer por mim?',
  'Quais documentos você usa para responder?',
  'Mostre no mapa os pontos mais relevantes',
]

// Texto de boas-vindas da tela vazia.
export const WELCOME_TEXT =
  'Pergunte em linguagem natural. Eu mostro os passos, cito as fontes e peço confirmação antes de qualquer ação.'
